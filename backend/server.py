import os
import shutil
import tempfile
import threading
from io import BytesIO
from urllib.parse import urlparse

from flask import Flask, request, send_file, jsonify
from werkzeug.utils import secure_filename
import yt_dlp

# Inizializziamo l'applicazione Flask
# CORS non serve: il frontend chiama l'API sullo stesso dominio, passando da Nginx
app = Flask(__name__)

# Il corpo delle richieste non può superare 4 KB (basta e avanza per un link)
app.config['MAX_CONTENT_LENGTH'] = 4 * 1024

# Domini accettati per il download
DOMINI_CONSENTITI = {
    'youtube.com', 'www.youtube.com', 'm.youtube.com',
    'music.youtube.com', 'youtu.be'
}

# Limiti sulle risorse
DURATA_MASSIMA_SECONDI = 15 * 60              # 15 minuti
DIMENSIONE_MASSIMA_BYTE = 100 * 1024 * 1024   # 100 MB
CONVERSIONI_MAX = 2                           # conversioni contemporanee
conversioni_attive = threading.BoundedSemaphore(CONVERSIONI_MAX)


# Risposte di errore sempre in JSON, senza pagine HTML con dettagli del server
@app.errorhandler(404)
def non_trovato(_errore):
    return jsonify({'error': 'Risorsa non trovata'}), 404


@app.errorhandler(405)
def metodo_non_consentito(_errore):
    return jsonify({'error': 'Metodo non consentito'}), 405


@app.errorhandler(413)
def richiesta_troppo_grande(_errore):
    return jsonify({'error': 'Richiesta troppo grande'}), 413


def url_consentito(url):
    """Accetta solo link http/https verso domini YouTube."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    host = (parsed.hostname or '').lower()
    return parsed.scheme in ('http', 'https') and host in DOMINI_CONSENTITI


@app.route('/api/download', methods=['POST'])
def download_audio():
    # 1. Recuperiamo i dati inviati da React in formato JSON
    data = request.get_json(silent=True) or {}
    url = data.get('url')

    if not isinstance(url, str) or not url.strip():
        return jsonify({'error': 'URL non fornito'}), 400

    url = url.strip()
    if not url_consentito(url):
        return jsonify({'error': 'Sono accettati solo link YouTube'}), 400

    # Se ci sono già troppe conversioni in corso, rifiutiamo subito
    if not conversioni_attive.acquire(blocking=False):
        return jsonify({'error': 'Server occupato, riprova tra poco'}), 503

    # 2. Creiamo una cartella temporanea (solo dopo aver validato l'URL)
    temp_dir = tempfile.mkdtemp()

    # 3. Impostiamo le opzioni di yt-dlp
    opzioni = {
        'format': 'bestaudio/best',
        'noplaylist': True,                       # mai scaricare playlist intere
        'allowed_extractors': ['youtube'],        # solo l'estrattore YouTube
        'max_filesize': DIMENSIONE_MASSIMA_BYTE,  # niente file enormi
        'socket_timeout': 30,                     # niente connessioni appese all'infinito
        'writemetadata': True,
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
        # Nome del file sul disco: l'ID del video (sicuro)
        'outtmpl': os.path.join(temp_dir, '%(id)s.%(ext)s'),
        'quiet': True
    }

    try:
        with yt_dlp.YoutubeDL(opzioni) as ydl:
            # Prima leggiamo solo le informazioni, senza scaricare nulla
            info = ydl.extract_info(url, download=False)

            # Blocchiamo video troppo lunghi e dirette (che non hanno durata)
            durata = info.get('duration') or 0
            if durata == 0 or durata > DURATA_MASSIMA_SECONDI:
                return jsonify({'error': 'Video troppo lungo (max 15 minuti) o diretta non supportata'}), 400

            # Ora scarichiamo davvero
            info = ydl.process_ie_result(info, download=True)
            filename = ydl.prepare_filename(info)
            base, _ = os.path.splitext(filename)
            mp3_filepath = f"{base}.mp3"

        # Controllo di sicurezza: il file deve stare DENTRO la cartella temporanea
        real_temp = os.path.realpath(temp_dir)
        real_file = os.path.realpath(mp3_filepath)
        if not real_file.startswith(real_temp + os.sep) or not os.path.isfile(real_file):
            return jsonify({'error': 'File non valido'}), 400

        # Nome mostrato all'utente: il titolo, ripulito da caratteri pericolosi
        nome_pulito = secure_filename(info.get('title', '')) or 'audio'

        # Leggiamo il file in memoria, così la cartella si può cancellare subito
        with open(real_file, 'rb') as f:
            contenuto = BytesIO(f.read())

        # 4. Inviamo il file MP3 al browser dell'utente come download
        return send_file(
            contenuto,
            as_attachment=True,
            download_name=f"{nome_pulito}.mp3",
            mimetype='audio/mpeg'
        )

    except yt_dlp.utils.DownloadError:
        # Video non disponibile, privato, bloccato... dettagli solo nei log
        app.logger.exception("Download non riuscito")
        return jsonify({'error': 'Impossibile scaricare questo video'}), 400

    except Exception:
        # Errore interno: dettagli completi solo nei log, mai all'utente
        app.logger.exception("Errore interno durante la conversione")
        return jsonify({'error': 'Errore durante la conversione, riprova più tardi'}), 500

    finally:
        # 5. In ogni caso (successo o errore) cancelliamo la cartella temporanea
        shutil.rmtree(temp_dir, ignore_errors=True)
        conversioni_attive.release()


if __name__ == '__main__':
    # Debug spento di default: si attiva solo con FLASK_DEBUG=1
    debug = os.environ.get('FLASK_DEBUG', '0') == '1'
    app.run(host='0.0.0.0', port=5000, debug=debug)
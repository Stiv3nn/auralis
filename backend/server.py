import os
import tempfile
from urllib.parse import urlparse

from flask import Flask, request, send_file, jsonify
from flask_cors import CORS
from werkzeug.utils import secure_filename
import yt_dlp

# Inizializziamo l'applicazione Flask e abilitiamo CORS
app = Flask(__name__)
CORS(app, expose_headers=["Content-Disposition"])

# Domini accettati per il download
DOMINI_CONSENTITI = {
    'youtube.com', 'www.youtube.com', 'm.youtube.com',
    'music.youtube.com', 'youtu.be'
}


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

    # 2. Creiamo una cartella temporanea (solo dopo aver validato l'URL)
    temp_dir = tempfile.mkdtemp()

    # 3. Impostiamo le opzioni di yt-dlp
    opzioni = {
        'format': 'bestaudio/best',
        'noplaylist': True,                # mai scaricare playlist intere
        'allowed_extractors': ['youtube'], # solo l'estrattore YouTube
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
            # Scarichiamo e ricaviamo il percorso del file MP3 generato
            info = ydl.extract_info(url, download=True)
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

        # 4. Inviamo il file MP3 al browser dell'utente come download
        return send_file(
            real_file,
            as_attachment=True,
            download_name=f"{nome_pulito}.mp3"
        )

    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    # Debug spento di default: si attiva solo con FLASK_DEBUG=1
    debug = os.environ.get('FLASK_DEBUG', '0') == '1'
    app.run(host='0.0.0.0', port=5000, debug=debug)
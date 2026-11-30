# 1. Usa l'immagine base ufficiale di Python
FROM python:3.11-slim

# 2. Installa FFmpeg nel sistema operativo del container
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*

# 3. Crea un utente normale (non root) per far girare l'app
RUN useradd --create-home --uid 1000 appuser

# 4. Imposta la cartella di lavoro e assegnala all'utente
WORKDIR /app
RUN chown appuser:appuser /app

# 5. Copia il file delle dipendenze e installale (come root, va bene)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 6. Copia il codice del backend, di proprietà dell'utente normale
COPY --chown=appuser:appuser . .

# 7. Da qui in poi tutto gira come utente normale
USER appuser

# 8. Esponi la porta 5000 (dove gira Flask)
EXPOSE 5000

# 9. Comando per avviare il server Flask
CMD ["python", "server.py"]
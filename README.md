# Newsbot

Newsbot legge feed RSS o Atom, traduce in italiano i titoli e gli estratti e li pubblica in un canale Telegram. Conserva uno storico locale per saltare le notizie già pubblicate.

## Avvio rapido

1. Installa Python 3.11. Apri un terminale nella cartella del repository.
2. Esegui `python -m venv .venv`. Attiva l’ambiente con `source .venv/bin/activate` su macOS o Linux, oppure `.venv\Scripts\Activate.ps1` in PowerShell.
3. Esegui `python -m pip install -r requirements.txt`.
4. Crea un bot con [@BotFather](https://t.me/BotFather) e aggiungilo a un canale di prova come amministratore con il permesso di pubblicare.
5. Copia `.env.example` in `.env`. Inserisci il token, l’identificativo del canale e uno o più URL di feed separati da virgole. Per un canale pubblico puoi usare il suo `@username`. Per un canale privato usa il suo ID numerico con prefisso `-100`.
6. Esegui `python newsbot.py`. Il primo ciclo parte pochi secondi dopo l’avvio e pubblica fino al limite configurato.

## Uso

| Comando | Funzione |
| --- | --- |
| `/start` | Verifica che il bot risponda. |
| `/status` | Mostra il numero dei feed, la frequenza e il limite per ciclo. |
| `/postnow` | Avvia un ciclo di pubblicazione e risponde con il numero di invii riusciti. |

Per usare gli ultimi due comandi, inserisci il tuo ID utente numerico in `TELEGRAM_OPERATOR_IDS`. Se il campo è vuoto, resta attiva la pubblicazione programmata.

Consulta la [guida operativa](docs/wiki/Home.md) per configurazione, storico, dati inviati ai servizi esterni e problemi comuni.

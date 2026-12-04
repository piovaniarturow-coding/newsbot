# Guida operativa di Newsbot

## Configurazione

| Variabile | Valore |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | Token fornito da BotFather. |
| `TELEGRAM_CHANNEL_ID` | `@username` del canale pubblico o identificativo numerico del canale. |
| `NEWS_FEEDS` | URL HTTP o HTTPS dei feed RSS o Atom, separati da virgole. L’ordine dei feed decide la priorità di pubblicazione. |
| `TELEGRAM_OPERATOR_IDS` | Elenco facoltativo di ID utente Telegram numerici, positivi e separati da virgole. Abilita `/postnow` e `/status` per quegli utenti. |
| `CHECK_INTERVAL_MINUTES` | Minuti tra le scansioni. Il valore predefinito è `20`. |
| `MAX_POSTS_PER_RUN` | Massimo di invii riusciti per ciclo. Il valore predefinito è `3`. |
| `POSTED_STATE_PATH` | Percorso dello storico. Il valore predefinito è `posted_ids.json` nella cartella del bot. Per un percorso personalizzato, usa `state/` o una directory fuori dal repository. |

## Pubblicazione e storico

- Usa un solo processo per token e file di stato. Per avviarlo come servizio, conserva lo storico in una directory persistente scrivibile dall’utente del servizio.
- Con uno storico vuoto il bot può pubblicare anche articoli già presenti nei feed. Quando sposti il bot, copia lo storico per mantenere la deduplicazione.
- A ogni invio riuscito, il bot salva un hash del link o dell’identificatore della notizia. Lo storico va conservato insieme alla configurazione privata.

## Dati e servizi esterni

- I titoli e gli estratti dei feed passano al servizio di traduzione Google tramite `deep-translator`. Se la traduzione fallisce, viene usato il testo originale.
- Telegram riceve i messaggi finali e li rende visibili ai lettori del canale. Usa fonti che permettono la ripubblicazione degli estratti.
- Tieni `.env` e lo storico fuori da Git. In caso di esposizione del token, revocalo tramite BotFather e aggiorna la configurazione.

## Problemi comuni

- **Telegram rifiuta l’invio.** Controlla l’identificativo del canale e il permesso di pubblicazione del bot.
- **Comando riservato.** Controlla il tuo ID utente numerico in `TELEGRAM_OPERATOR_IDS` e riavvia il processo.
- **Nessun nuovo articolo.** Verifica gli URL dei feed e controlla se gli articoli sono già presenti nello storico.
- **Errore di salvataggio.** Controlla i permessi della directory di `POSTED_STATE_PATH` prima di riavviare.

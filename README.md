# Quizzone scientifico

Quiz a squadre per circa 15 gruppi: la domanda e le risposte (3-5) compaiono sul grande schermo, ogni squadra ha un dispositivo (micro:bit su edu:bit con pulsanti M5Stack) e **il primo tasto premuto blocca la risposta**. Risposte sbagliate tolgono punti. Il server gira su Windows, macOS e Linux.

```
squadre (micro:bit, radio) ))) base (micro:bit via USB) --- PC (server Python) --- browser: schermo + controllo
```

## Installazione (una volta)

1. Python 3.9 o piu' recente.
2. `pip install pyserial` (serve solo per il collegamento USB con la base; per provare senza hardware non serve).
3. Firmware: vedi `docs/HARDWARE.md` (prima fase: sonda dei pin).

## Uso

```
PYTHONPATH=server python3 -m quizzone validate           # controlla le domande
PYTHONPATH=server python3 -m quizzone ports              # elenca le porte (cerca [micro:bit])
PYTHONPATH=server python3 -m quizzone run                # avvia con la base collegata
PYTHONPATH=server python3 -m quizzone run --sim 12       # DEMO senza hardware: 12 squadre virtuali
```

Poi apri nel browser del PC:

- `http://localhost:8080/` sul proiettore (schermo grande, a tutto schermo con F11);
- `http://localhost:8080/control` per chi conduce.

Per comandare da un telefono: `run --host 0.0.0.0 --token LAPAROLA`, poi apri `http://IP-DEL-PC:8080/control?token=LAPAROLA`.

- **Attenzione**: Senza `--token` chiunque nella rete puo' comandare il quiz.

* `http://localhost:8080/questions` (o il pulsante *Domande* nel pannello): elenco di sola lettura di tutte le domande con la
  risposta corretta. All'apertura e' nascosto e il contenuto non viene nemmeno scaricato finche' non premi *Mostra*;
  *Nascondi*, `Esc`, il cambio di scheda o 60 s senza attivita' lo nascondono di nuovo e lo cancellano dalla pagina.
  Con `--token` serve anche qui. Mostra anche il numero di opzioni supportate.

### Svolgimento

1. Clicca *Prossima domanda* 

-> le squadre rispondono (si chiude da solo quando tutte hanno risposto, o allo scadere) 

2. Clicca *Mostra la risposta* 

3. Clicca *Prossima domanda*

4. (all'inizio di ogni round) *Presenta la manche*; (alla fine) *Classifica della manche*

5. (alla fine) *Verso la classifica finale* (suspense), poi *Vai alla classifica*

    - *Scarica risultati* produce un CSV

**Risposte per domanda**: i dispositivi hanno 4 tasti, quindi il server accetta al massimo 4 risposte per domanda (`--options N`, da 3 a 5, default 4; non serve toccare il firmware). 

**Se il server si ferma, riavvialo**: punteggi, squadre e domanda in corso vengono ripresi da `data/state.json`.

## Domande e traduzioni

- [`content/quiz.json`](content/quiz.json): id, risposta corretta (indice da 0), tempo, punti, penalita'.
  `series` e' il nome della serata; le domande sono divise in **round** (manche), ognuno con il suo nome:

  ```json
  "series": "Contromossa",
  "rounds": [
    {"name": {"it": "Riscaldamento", "en": "Warm-up"}, "questions": [{"id": "atmo", "correct": 1}, ...]},
    {"name": "Gran finale", "questions": [...]}
  ]
  ```

  Ogni round si apre con una schermata di presentazione (il nome della serata e quello del round). Durante un round
  lo schermo mostra il nome del round, "Domanda 3 di 4" dentro il round e solo i punti fatti in quel round; alla fine
  di ogni round *Classifica della manche* mostra la classifica di quel round, poi si prosegue. Prima della classifica
  finale c'e' una schermata di suspense. La classifica finale somma tutti i round,
  e il pannello di controllo mostra il totale (in grassetto) e i punti di ogni round. Le correzioni manuali (+50/-50)
  contano nel round in corso. Un vecchio `quiz.json` con `questions` al posto di `rounds` vale come un unico round.
- [`content/texts/it.json`](content/texts/it.json): testo, risposte e spiegazione (lingua di riferimento, obbligatoria).
- [`content/texts/en.json`](content/texts/en.json): traduzione, anche parziale: le domande mancanti escono in italiano.
- Interfaccia: [`server/web/i18n/it.json`](server/web/i18n/it.json), [`en.json`](server/web/i18n/en.json). 
Per una nuova lingua copia `en.json` e traduci i valori.* `python3 -m quizzone validate` segnala errori (numero di risposte diverso, id sconosciuti...).

## Aspetto

Tutti i colori sono variabili in `server/web/static/theme.css`.

## Struttura

| cartella | contenuto |
|----------|-----------|
| [`firmware/src`](firmware/src/) | firmware MakeCode (TypeScript): squadra, base, sonda |
| [`firmware/tools`](firmware/tools/) | build, controllo tipi, ponte di simulazione in tempo reale |
| [`firmware/tests`](firmware/tests/) | simulatore radio e test del firmware |
| [`server/quizzone`](server/quizzone/) | motore di gioco, protocollo, server HTTP |
| [`server/web`](server/web/) | schermo, controllo, traduzioni |
| [`protocol`](protocol/) | specifica e vettori di test condivisi |
| [`docs`](docs/) | hardware e protocollo di collaudo |

## Sviluppo

Vedi [docs/DEV.md](docs/DEV.md)

Test: vedi [docs/TEST_PROTOCOL.md](docs/TEST_PROTOCOL.md). Specifica: `protocol/PROTOCOL.md`.


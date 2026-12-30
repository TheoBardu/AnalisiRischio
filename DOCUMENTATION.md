# Correzioni al metodo di calcolo

Modifiche fatte sul ramo `correzioni-ermes` di `VRR_analisiDati` (rumore), `VRV_analisiDati`
(vibrazioni) e `AnalisiRischio`, dopo le osservazioni del cliente sulle ultime relazioni.

- Riferimento per il rumore: **UNI EN ISO 9612:2025**, strategia basata sui compiti. I numeri fra
  parentesi, come (3) o (C.6), sono quelli delle formule nella norma.
- Riferimento per le vibrazioni: le formule della relazione VIB, perché la ISO 9612 non le tratta.
- Architettura, nomi dei file e impaginazione degli Excel sono rimasti quelli di prima.
- I due backend funzionano ancora da soli e da AnalisiRischio, con risultati identici.

## Da sapere prima di rifare un lavoro

1. **I vecchi `averaged_data.csv` contengono ancora le medie sbagliate.** Il file viene riletto e
   non ricalcolato, quindi una nuova esecuzione da sola non basta.
2. Per rifare un lavoro: attivare «Rileggi i file di misura» ed eseguire; aggiungere di nuovo le
   misure integrative, che la rilettura cancella; disattivare la casella ed eseguire ancora.
3. Nella schermata *Tracce e integrative* la casella «Media energetica ponderata per i tempi» può
   essere ancora attiva, perché l'impostazione salvata prevale sul nuovo valore predefinito. Per
   seguire la formula (3) va disattivata.
4. Le relazioni vanno rigenerate dopo l'analisi: il picco dei vecchi Excel non comprende
   l'incertezza.

## Osservazioni del cliente

| N. | Osservazione | Esito |
|---|---|---|
| 1 | LAeq,Tp e LCeq,Tp calcolati con la media aritmetica | corretto |
| 2 | LEX,8h diviso per la somma dei tempi e non per 480 min | corretto |
| 3 | Incertezza del picco dichiarata ma non sommata | corretto |
| 4 | Classe non ALTA con picco oltre 137 dB(C) | corretto |
| 5 | Formula del PNR con (H−L)/8 invece di (M−L)/8 | corretto |
| 6 | Verifica dei DPI estesa anche alle sorgenti sotto 80 dB(A) | corretto |
| 7 | Valori dei DPI | corretto il calcolo; H, M, L vanno controllati negli Excel |
| 8 | Colonne slittate nelle misure del gruppo M4 | errore nei dati: ora il codice avvisa |
| 9 | 22 misure incoerenti fra i documenti | errore nei dati, da correggere a mano |
| 10 | Data di scadenza sbagliata | corretto, ora è calcolata |
| 11 | Segnaposto al posto della tabella delle misure sopra 85 dB | corretto |
| 12 | Archivio di strumenti e certificati | funzione nuova, non fatta |

## Rumore: calcolo (`VRR_analisiDati/analisi_datiVR.py`)

### Livello di una misura: `average_values`
- **Prima:** media aritmetica dei livelli delle sei parti della traccia.
- **Ora:** media energetica, formula (3): `L = 10·log10( 1/I · Σ 10^(0,1·Li) )`, per LAeq e LCeq.
- L'incertezza di campionamento u1a era già quella della formula (C.6).
- **Effetto:** il livello sale quando le parti sono diverse fra loro. Con 77,2 / 88,3 / 82,8 /
  70,6 / 66,0 / 77,6 dB(A) si passa da 77,1 a 82,2 dB(A).
- **Avviso nuovo:** elenco delle misure con parti che differiscono di oltre 3 dB (punto 9.3).

### Lettura delle tracce: `read_measure_file`
- **Prima:** la divisione in sei parti scartava i primi campioni e l'ultimo, e con loro un
  eventuale picco.
- **Ora:** si usano tutti i campioni.

### LEX,8h e incertezza: `analisi_8h`
- **LEX,8h, formula (5).** Prima si divideva per la somma dei tempi del gruppo, ora sempre per
  `T0 = 480` minuti. I tempi delle schede non vengono toccati.
- **Coefficienti di sensibilità (C.4).** Stessa correzione.
- **Incertezza (C.3).** Prima contava solo il compito con il contributo maggiore, ora si sommano
  i contributi di tutti i compiti.

### Picco: `incertezza_picco`
- **Allegato H.2:** `u = √(u2² + u3²)`, con u2 = 1,4 dB (strumento) e u3 = 1,0 dB (posizione).
- **Ora** l'incertezza si somma davvero al picco massimo del gruppo:
  - `PICCO_U_ESTESA = True` (predefinito): incertezza estesa, 1,65 · u = **+2,8 dB**;
  - `PICCO_U_ESTESA = False`: incertezza tipo, **+1,7 dB**.
- Da solo si imposta in `parameters.py`; in AnalisiRischio con la casella «Somma al picco
  l'incertezza estesa».
- Negli Excel la colonna `Ppeak` resta il valore misurato. `L_picco_C` e la riga «Massimo dei
  Lpicco,C + U» comprendono l'incertezza.

### Classe di rischio: `classe_di_rischio`
Vale la peggiore fra LEX,8h + U e picco + U. Un valore uguale alla soglia resta nella classe
inferiore, come nella tabella della relazione.

| Classe | LEX,8h + U | Lpicco,C + U |
|---|---|---|
| BASSA | fino a 80 dB(A) | fino a 135 dB(C) |
| MEDIA | fino a 85 dB(A) | fino a 137 dB(C) |
| ALTA | oltre 85 dB(A) | oltre 137 dB(C) |

### Verifica dei DPI: `applica_DPI_HML`, `calcola_PNR`, `get_scheda_DPI`
- **PNR**, con ΔL = LCeq − LAeq e H, M, L già ridotti del coefficiente beta:
  - ΔL ≤ 2 dB: `PNR = M − (H−M)/4 · (ΔL−2)`;
  - ΔL > 2 dB: `PNR = M − (M−L)/8 · (ΔL−2)`. Prima usava (H−L)/8.
- **Sorgenti considerate:** solo quelle sopra 80 dB(A) (`SOGLIA_LEQA_DPI` in `config.py`). Il PNR
  si calcola per ogni sorgente e si combina in energia, pesato sui tempi.
- **Nessuna sorgente sopra 80 dB(A):** la valutazione è «non necessario».
- **Manca il valore di una misura del gruppo:** la valutazione è «dati mancanti».
- **Picco sotto il DPI:** `Lpicco − (L − 5)`. Prima si sottraeva L + 5, con una protezione
  sovrastimata di 10 dB.
- **H, M, L** si leggono dal nome della colonna e non dalla posizione. Un avviso segnala i DPI che
  non rispettano H ≥ M ≥ L.

### Controlli sulle misure: `get_scheda_info`
- Misura presente due volte con gli stessi valori: usata una volta sola, con avviso.
- Misura presente due volte con valori diversi: errore, con l'ID da correggere.
- Picco non superiore al LAeq: avviso, di solito le colonne sono slittate.
- Misura della scheda senza valori: avviso, e il LEX,8h del gruppo resta vuoto.

### Utility
- **`crea_excel_dati.py`:** la colonna «PPEAK(C) + U(Lpicco,C)» contiene davvero la somma.
- **`gestore_tracce_integrative.py`:** u1a divisa per √I (C.6); media non pesata sui tempi come
  predefinito (3); gli ID già presenti vengono saltati invece che duplicati.
- **`allungamento_traccia_csv.py` e `_xlsx.py`:** calcolo invariato, solo un avviso. Ripetere una
  traccia non aggiunge misure e rende l'incertezza più bassa del vero (9.3.3).

## Relazione del rumore

- **Modello `Modelli/docx/strutture/Modello_RUM.docx`:** corrette le formule del PNR, di u1a (C.6)
  e di u1 del picco (H.9); incertezza del picco allineata all'allegato H.2 (1,4 dB, prima 1,2).
- **Tabella nuova «Misure oltre i valori superiori di azione»** al posto del segnaposto: misure con
  LAeq,Tp sopra 85 dB(A) o picco + U sopra 137 dB(C), compilata in automatico.
- L'originale è nella stessa cartella, `Modello_RUM_copia_2026-12-29.docx`.
- Le correzioni si possono riapplicare a un altro modello; rilanciarle non crea doppioni:

```bash
python utility/fix_template_RUM.py iso9612 /percorso/Modello.docx
```

Il nuovo `write_docx_Rumore.py` va usato con il modello corretto. Un modello vecchio funziona
ancora, ma senza la tabella e con le formule sbagliate nel testo.

## Vibrazioni (`VRV_analisiDati/analisi_datiVIB.py`)

- **Incertezza di campionamento:** `UA = √( Σ(ak − a)² / (N·(N−1)) )`, con N misure disponibili.
  - Mano-braccio: prima il 6 era fuori dalla radice e UA risultava 2,4 volte più piccola.
  - Corpo intero: con tre misure era già giusta; cambia solo con due.
- **Una sola misura mano-braccio:** restano le incertezze di posizionamento e strumento. Prima U
  valeva 0.
- **Classe:** un valore uguale alla soglia resta nella classe inferiore.
- `README.md` e `tests/general_test.py` sono aggiornati di conseguenza.

## AnalisiRischio

- **Scadenza:** `ANNI_REVISIONE = 4` in `core/configurazione.py`. È la data di emissione della
  revisione più 4 anni, stesso giorno e mese, per rumore e vibrazioni. Il campo è in sola lettura
  e si ricalcola anche quando si legge un vecchio `relazione_dati.json` o si genera il documento.
- **Parametri:** `runner/runner_rumore.py` passa al calcolo anche le soglie delle classi e i valori
  del picco. Prima le soglie salvate non arrivavano ad `analisi_8h`.
- **Schermata Superamenti:** conta anche il limite di 140 dB(C) sul picco.
- **Somma dei tempi diversa da 480:** resta un avviso; il testo non dice più che l'analisi si ferma.
- **Misure integrative:** il controllo dice che gli ID già presenti verranno saltati.

## Limiti rimasti

- **Tre misure separate per compito (9.3.3).** La norma non ammette di ottenerle dividendo una
  traccia unica. Le sei parti sono rimaste per scelta, con un avviso: per la piena conformità
  servono misure separate sul campo.
- **Incertezza sulla durata dei compiti (u1b).** Vale 0, perché le schede hanno un solo tempo per
  compito.
- **Gruppi con U molto alta.** Se le parti di una traccia sono molto diverse, U può arrivare a
  10 dB: conviene controllare la traccia o ripetere la misura.
- **Vibrazioni, dati dei costruttori.** L'incertezza K entra sia nel valore sia nell'incertezza. È
  una scelta prudente già documentata, non modificata.
- **Colori dell'iperprotezione.** La relazione e l'Excel usano colori diversi; lasciati com'erano.

## Dati da correggere a mano

- **Gruppo M4:** DD105, DD106, EE107, EE108, FF107, FF108 e WW29 hanno il picco più basso del LAeq.
- **22 misure incoerenti** indicate dal cliente.
- **Scheda_DPI con M e L scambiati** (DPI1–DPI5): finché non si correggono, PNR e valutazione di
  efficacia di quei DPI non sono affidabili.

## Verifiche fatte

```bash
python tests/test_iso9612.py     # in VRR_analisiDati: 53 verifiche
python tests/general_test.py     # in VRV_analisiDati: 79 verifiche
```

- `test_iso9612.py` riproduce l'esempio dell'allegato D: 80,8 e 90,1 dB per i compiti e
  LEX,8h = 84,3 dB. L'incertezza risulta 2,6 dB; la norma riporta 2,5 perché arrotonda i passaggi.
- Cinque lavori reali, eseguiti su copie: Excel identici cella per cella fra backend da solo e
  AnalisiRischio, sia per il rumore sia per le vibrazioni.
- `VR8h_totale_aggiornato.xlsx` confrontato con quello di riferimento: stessi fogli, colonne, celle
  unite e larghezze. Cambiano i numeri, l'etichetta del picco e le righe doppie, ora tolte.
- Relazioni di rumore e vibrazioni generate, convertite in PDF e controllate.

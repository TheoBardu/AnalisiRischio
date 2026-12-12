#! /usr/bin/env python3
"""
Esecuzione delle utility di VRR per le tracce fonometriche.

    pulizia_traccia_fonometrica.py    rimozione dei blocchi anomali di una traccia
    gestore_tracce_integrative.py     misure integrative -> averaged_data.csv
    inserisci_misure_integrative.py   misure integrative -> Rilievi_Fonometrici.xlsx

I tre script si usano modificando le costanti in testa al file e lanciandolo.
Qui si fa la stessa cosa senza toccarli: si carica il modulo, se ne
sovrascrivono le costanti con i valori arrivati dall'interfaccia e se ne chiama
main(). Le funzioni degli script leggono le costanti come globali del modulo al
momento della chiamata, quindi la logica resta esattamente quella dello script.

Gira in un processo separato come gli altri runner: VRR importa un modulo
chiamato 'config' e gli script stampano su stdout, che qui diventa il canale
degli eventi.

Per la pulizia c'e' anche la simulazione: le stesse funzioni dello script
(lettura, selezione dei blocchi, report) senza il salvataggio finale.

USO: python runner_utility.py <configurazione.json>
"""

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from runner import protocollo                                     # noqa: E402
from runner.protocollo import carica_modulo, emetti, log          # noqa: E402

# script di VRR/utility e costanti che l'interfaccia puo' sovrascrivere: un
# nome fuori elenco e' un errore, non un globale nuovo che lo script ignorerebbe
SCRIPT = {
    'pulizia': ('pulizia_traccia_fonometrica', (
        'INPUT_FILE', 'OUTPUT_DIR', 'N_BLOCKS', 'MIN_MINUTES', 'DELTA_D',
        'MANUAL_MODE', 'MANUAL_LEVEL_DB', 'XLSX_SHEET', 'XLSX_TIME_COL',
        'XLSX_LAEQ_COL', 'XLSX_FIRST_ROW', 'CSV_ENCODING', 'TIME_STEP_S')),
    'integrative_csv': ('gestore_tracce_integrative', (
        'EXCEL_TRACCE_INTEGRATIVE', 'CSV_data_FILE', 'FOGLIO_EXCEL',
        'COLONNA_ID_MISURA', 'COLONNA_DESCRIZIONE', 'GRUPPI_MISURE',
        'PONDERA_PER_TEMPO', 'TIPO_DEVIAZIONE_STANDARD',
        'GESTISCI_COLONNA_INDICE')),
    'integrative_rilievi': ('inserisci_misure_integrative', (
        'EXCEL_MISURE_INTEGRATIVE', 'EXCEL_RILIEVI_FONOMETRICI',
        'FOGLIO_MISURE_INTEGRATIVE', 'FOGLIO_RILIEVI_FONOMETRICI',
        'COLONNA_ID_INTEGRATIVE', 'COLONNA_ID_RILIEVI', 'GRUPPI_MISURE',
        'COLONNA_INIZIO_DESTINAZIONE', 'SOVRASCRIVI_CELLE_ESISTENTI',
        'CREA_BACKUP')),
}


def carica_script(cartella_vrr, chiave):
    """Importa lo script di VRR/utility. OUTPUT: (modulo, costanti ammesse)."""
    if chiave not in SCRIPT:
        raise ValueError(f'Utility sconosciuta: {chiave}')
    nome, ammesse = SCRIPT[chiave]
    sys.path.insert(0, cartella_vrr)
    return carica_modulo(os.path.join(cartella_vrr, 'utility'), nome), ammesse


def sovrascrivi(modulo, ammesse, valori):
    """Sostituisce le costanti dello script con quelle dell'interfaccia."""
    for nome, valore in (valori or {}).items():
        if nome not in ammesse:
            raise ValueError(f'Costante non prevista per {modulo.__name__}: {nome}')
        if not hasattr(modulo, nome):
            raise RuntimeError(
                f'Lo script non definisce piu\' {nome}: e\' cambiato e i valori '
                f'dell\'interfaccia non sono piu\' affidabili.')
        setattr(modulo, nome, valore)
        log(f'{nome} = {valore!r}')


def simula_pulizia(modulo):
    """
    main() della pulizia senza il salvataggio finale.

    Stesse funzioni e stesso ordine dello script: validazione, lettura,
    selezione dei blocchi e report. Nessun file viene scritto.
    """
    modulo.validate_settings()
    in_path = Path(modulo.INPUT_FILE)
    if not in_path.is_file():
        raise FileNotFoundError(f'File di input non trovato: {in_path}')

    ext = in_path.suffix.lower()
    if ext == '.csv':
        trace = modulo.read_csv(in_path)
    elif ext in ('.xlsx', '.xlsm'):
        trace = modulo.read_xlsx(in_path)
    else:
        raise ValueError(f'Estensione non supportata: {ext} (usare .csv o .xlsx)')

    keep, info = modulo.select_blocks(trace.laeq)
    modulo.print_report(trace.laeq, keep, info)
    print('\nSimulazione: nessun file salvato.')


def esegui(cfg):
    chiave = cfg.get('script', '')
    modulo, ammesse = carica_script(cfg['percorso_vrr'], chiave)
    sovrascrivi(modulo, ammesse, cfg.get('valori', {}))
    log(f'— esecuzione di {os.path.basename(modulo.__file__)} —')
    if chiave == 'pulizia' and cfg.get('simulazione'):
        simula_pulizia(modulo)
    else:
        modulo.main()
    sys.stdout.flush()


def main():
    cfg = protocollo.leggi_configurazione()
    protocollo.cattura_stampe()
    inizio = time.time()
    try:
        esegui(cfg)
        ok = True
    except SystemExit as uscita:
        # gli script non chiamano sys.exit() da main(), ma se lo facessero il
        # codice diverso da zero resta un errore
        ok = not uscita.code
    except Exception as errore:
        sys.stdout.flush()
        log(f'{type(errore).__name__}: {errore}', 'error')
        ok = False
    emetti({'tipo': 'fine', 'ok': ok, 'durata': round(time.time() - inizio, 1)})
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())

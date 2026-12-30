#! /usr/bin/env python3
"""
Utility delle tracce fonometriche: impostazioni, controlli e lancio.

Le utility stanno in VRR/utility e non vengono modificate:

    pulizia_traccia_fonometrica.py    ('pulizia')
    gestore_tracce_integrative.py     ('integrative_csv')
    inserisci_misure_integrative.py   ('integrative_rilievi')
    allungamento_traccia_csv.py       ('allungamento_csv')
    allungamento_traccia_xlsx.py      ('allungamento_xlsx')

Le si esegue con runner/runner_utility.py, che ne sovrascrive le costanti e ne
chiama main() (i due script di allungamento non ce l'hanno: li esegue interi). Qui si preparano quelle costanti a partire da ciò che compila
l'interfaccia.

Impostazioni e percorsi stanno in due posti diversi:

  - le impostazioni (blocchi, soglie, nomi dei fogli, colonne, gruppi...) sono
    dell'installazione e finiscono in ~/.analisirischio/parametri_utility_rumore.json;
    i default sono quelli scritti in testa agli script, letti dal sorgente;
  - i file su cui lavorare sono dell'azienda: si ricavano dalla cartella aperta
    e restano per la sessione.

Il foglio delle misure integrative è uno solo e lo leggono due script, che però
contano le colonne in modo diverso (gestore_tracce_integrative da 0,
inserisci_misure_integrative da 1). L'interfaccia mostra le lettere di Excel e
la conversione avviene qui, una volta per script.
"""

import ast
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

from core import configurazione

CARTELLA_PROGETTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER = os.path.join(CARTELLA_PROGETTO, 'runner', 'runner_utility.py')

FILE_SCRIPT = {
    'pulizia': 'pulizia_traccia_fonometrica.py',
    'integrative_csv': 'gestore_tracce_integrative.py',
    'integrative_rilievi': 'inserisci_misure_integrative.py',
    'allungamento_csv': 'allungamento_traccia_csv.py',
    'allungamento_xlsx': 'allungamento_traccia_xlsx.py',
}

NOMI_SCRIPT = {
    'pulizia': 'Pulizia traccia',
    'integrative_csv': 'Integrative → averaged_data.csv',
    'integrative_rilievi': 'Integrative → Rilievi fonometrici',
    'allungamento_csv': 'Allungamento traccia CSV',
    'allungamento_xlsx': 'Allungamento traccia XLSX',
}

# estensione della traccia che ciascuno script di allungamento sa trattare
ESTENSIONE_ALLUNGAMENTO = {'allungamento_csv': '.csv', 'allungamento_xlsx': '.xlsx'}

NOME_MEDIE = 'averaged_data.csv'
NOME_RILIEVI = 'Rilievi_Fonometrici.xlsx'
MAX_GRUPPI = 6
CAMPI_GRUPPO = ('tempo', 'laeq', 'lceq', 'picco_c')

# Valori di riserva, uguali a quelli degli script al momento della scrittura:
# valgono solo se il sorgente non si riesce a leggere.
RISERVA = {
    'pulizia': {
        'OUTPUT_DIR': os.path.expanduser('~/Desktop'), 'N_BLOCKS': 500,
        'MIN_MINUTES': 8, 'DELTA_D': 2.0, 'MANUAL_MODE': False,
        'MANUAL_LEVEL_DB': 90.0, 'XLSX_SHEET': 'Profilo storico',
        'XLSX_TIME_COL': 2, 'XLSX_LAEQ_COL': 3, 'XLSX_FIRST_ROW': 2,
        'CSV_ENCODING': 'latin-1', 'TIME_STEP_S': 1,
    },
    'integrative_csv': {
        'FOGLIO_EXCEL': 'misure integrative rumore ', 'COLONNA_ID_MISURA': 0,
        'COLONNA_DESCRIZIONE': 1,
        'GRUPPI_MISURE': [
            {'tempo': 6, 'laeq': 7, 'lceq': 8, 'picco_c': 9},
            {'tempo': 12, 'laeq': 13, 'lceq': 14, 'picco_c': 15},
            {'tempo': 16, 'laeq': 17, 'lceq': 18, 'picco_c': 19}],
        # media energetica non pesata sui tempi: ISO 9612, formula (3)
        'PONDERA_PER_TEMPO': False, 'TIPO_DEVIAZIONE_STANDARD': 'campione',
        'GESTISCI_COLONNA_INDICE': True,
    },
    'integrative_rilievi': {
        'FOGLIO_RILIEVI_FONOMETRICI': 'Dati', 'COLONNA_ID_RILIEVI': 1,
        'COLONNA_INIZIO_DESTINAZIONE': 7, 'SOVRASCRIVI_CELLE_ESISTENTI': True,
        'CREA_BACKUP': True,
    },
    'allungamento_csv': {'Ttot': 6, 'TIME_FMT': '%H:%M:%S'},
    'allungamento_xlsx': {
        'Ttot': 6, 'SHEET_NAME': 'Profilo storico', 'TIME_FMT': '%Y-%m-%d  %H:%M:%S',
        'TIME_COL_HEADER': 'Data/Tempo', 'TIPO_COL_HEADER': 'Tipo di registrazione',
        'STOP_MARKER': 'Fermare',
    },
}

# costanti con un valore intero obbligatorio: gli script le usano come indici
# o, per la pulizia, le validano con isinstance(..., int)
INTERI = {'N_BLOCKS', 'MIN_MINUTES', 'XLSX_FIRST_ROW', 'TIME_STEP_S'}
DECIMALI = {'DELTA_D', 'MANUAL_LEVEL_DB'}


# ---------------------------------------------------------------------------
# Colonne di Excel
# ---------------------------------------------------------------------------

def lettera(numero):
    """1 -> 'A', 27 -> 'AA'."""
    testo = ''
    numero = int(numero)
    while numero > 0:
        numero, resto = divmod(numero - 1, 26)
        testo = chr(65 + resto) + testo
    return testo


def numero_colonna(testo):
    """'A' -> 1, 'AA' -> 27. Accetta anche un numero (1 = A). Errore se non valido."""
    valore = str(testo if testo is not None else '').strip().upper()
    if valore.isdigit() and int(valore) >= 1:
        return int(valore)
    if not valore or not valore.isalpha() or not valore.isascii():
        raise ValueError(f'Colonna non valida: {testo!r} (usare lettere come A, G, AB)')
    numero = 0
    for carattere in valore:
        numero = numero * 26 + (ord(carattere) - 64)
    return numero


# ---------------------------------------------------------------------------
# Default letti dagli script
# ---------------------------------------------------------------------------

def _costanti_script(nome_file):
    """
    Costanti letterali definite in testa a uno script, senza eseguirlo.

    OUTPUT: dict nome -> valore; vuoto se lo script non si trova o non si legge
    """
    cartella = configurazione.config().get('percorso_vrr', '')
    percorso = os.path.join(cartella, 'utility', nome_file)
    try:
        with open(percorso, encoding='utf-8') as f:
            albero = ast.parse(f.read(), percorso)
    except (OSError, SyntaxError, ValueError):
        return {}
    costanti = {}
    for nodo in albero.body:
        if isinstance(nodo, ast.Assign) and len(nodo.targets) == 1 \
                and isinstance(nodo.targets[0], ast.Name):
            try:
                costanti[nodo.targets[0].id] = ast.literal_eval(nodo.value)
            except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
                pass
    return costanti


def _default_script(chiave):
    valori = dict(RISERVA[chiave])
    letti = _costanti_script(FILE_SCRIPT[chiave])
    for nome in valori:
        if nome in letti:
            valori[nome] = letti[nome]
    return valori


def impostazioni_predefinite():
    """
    Impostazioni nel formato dell'interfaccia, con i default degli script.

    OUTPUT: {'pulizia': {...}, 'foglio': {...}, 'integrative_csv': {...},
             'integrative_rilievi': {...}, 'allungamento_csv': {...},
             'allungamento_xlsx': {...}}
    """
    pulizia = _default_script('pulizia')
    pulizia['XLSX_TIME_COL'] = lettera(pulizia['XLSX_TIME_COL'])
    pulizia['XLSX_LAEQ_COL'] = lettera(pulizia['XLSX_LAEQ_COL'])

    gestore = _default_script('integrative_csv')
    rilievi = _default_script('integrative_rilievi')

    # il foglio integrativo si descrive una volta sola: fa fede lo script che
    # lo legge per primo nel flusso di lavoro, gestore_tracce_integrative
    foglio = {
        'foglio': gestore.pop('FOGLIO_EXCEL'),
        'colonna_id': lettera(gestore.pop('COLONNA_ID_MISURA') + 1),
        'colonna_descrizione': lettera(gestore.pop('COLONNA_DESCRIZIONE') + 1),
        'gruppi': [{campo: lettera(g[campo] + 1) for campo in CAMPI_GRUPPO}
                   for g in gestore.pop('GRUPPI_MISURE')],
    }
    rilievi['FOGLIO_RILIEVI_FONOMETRICI'] = rilievi['FOGLIO_RILIEVI_FONOMETRICI'] or ''
    rilievi['COLONNA_ID_RILIEVI'] = lettera(rilievi['COLONNA_ID_RILIEVI'])
    rilievi['COLONNA_INIZIO_DESTINAZIONE'] = lettera(rilievi['COLONNA_INIZIO_DESTINAZIONE'])

    return {'pulizia': pulizia, 'foglio': foglio,
            'integrative_csv': gestore, 'integrative_rilievi': rilievi,
            'allungamento_csv': _default_script('allungamento_csv'),
            'allungamento_xlsx': _default_script('allungamento_xlsx')}


def impostazioni():
    """Impostazioni salvate, completate con i default per le chiavi mancanti."""
    predefinite = impostazioni_predefinite()
    salvate = configurazione.leggi(configurazione.PARAMETRI_UTILITY_RUMORE, {})
    for sezione, valori in predefinite.items():
        if isinstance(salvate.get(sezione), dict):
            valori.update(salvate[sezione])
    return predefinite


def salva_impostazioni(dati):
    """Riscrive le impostazioni; le sezioni non indicate restano come sono."""
    attuali = impostazioni()
    for sezione in attuali:
        if isinstance((dati or {}).get(sezione), dict):
            attuali[sezione].update(dati[sezione])
    configurazione.scrivi(configurazione.PARAMETRI_UTILITY_RUMORE, attuali)
    return attuali


def percorsi_predefiniti(scansione):
    """
    File di lavoro proposti per la cartella aperta.

    OUTPUT: {'cartella_tracce', 'INPUT_FILE', 'file2extend', 'file_integrativo',
             'CSV_data_FILE', 'EXCEL_RILIEVI_FONOMETRICI'}
    """
    ramo = (scansione or {}).get('rumore', {}) or {}
    misure = ramo.get('misure', '')
    output = ramo.get('output', '')
    return {
        'cartella_tracce': misure,
        'INPUT_FILE': '',
        'file2extend': '',
        # negli esempi degli script il foglio integrativo sta nella scheda
        # dei gruppi della root
        'file_integrativo': (scansione or {}).get('scheda', ''),
        'CSV_data_FILE': os.path.join(misure, 'data', NOME_MEDIE) if misure else '',
        'EXCEL_RILIEVI_FONOMETRICI': os.path.join(output, NOME_RILIEVI) if output else '',
    }


# ---------------------------------------------------------------------------
# Costanti da passare agli script
# ---------------------------------------------------------------------------

def _intero(nome, valore):
    try:
        numero = float(str(valore).replace(',', '.'))
    except (TypeError, ValueError):
        raise ValueError(f'{nome}: serve un numero intero, non {valore!r}')
    if not numero.is_integer():
        raise ValueError(f'{nome}: serve un numero intero, non {valore!r}')
    return int(numero)


def _decimale(nome, valore):
    try:
        return float(str(valore).replace(',', '.'))
    except (TypeError, ValueError):
        raise ValueError(f'{nome}: serve un numero, non {valore!r}')


def _gruppi(foglio, base):
    """Gruppi del foglio integrativo con gli indici dello script (base 0 o 1)."""
    gruppi = []
    for posizione, gruppo in enumerate(foglio.get('gruppi') or [], 1):
        if not any(str(gruppo.get(c) or '').strip() for c in CAMPI_GRUPPO):
            continue    # riga lasciata vuota nell'interfaccia
        voce = {}
        for campo in CAMPI_GRUPPO:
            try:
                voce[campo] = numero_colonna(gruppo.get(campo)) - 1 + base
            except ValueError as errore:
                raise ValueError(f'Gruppo {posizione}, {campo}: {errore}')
        gruppi.append(voce)
    if not gruppi:
        raise ValueError('Definire almeno un gruppo di misura nel foglio integrativo.')
    if len(gruppi) > MAX_GRUPPI:
        raise ValueError(f'Sono supportati al massimo {MAX_GRUPPI} gruppi di misurazione.')
    return gruppi


def costanti(chiave, imp, percorsi):
    """
    Costanti dello script a partire da impostazioni e percorsi dell'interfaccia.

    OUTPUT: dict nome costante -> valore, pronto per runner_utility.py
    Solleva ValueError con un messaggio leggibile se un valore non va.
    """
    if chiave == 'pulizia':
        p = dict(imp['pulizia'])
        valori = {
            'INPUT_FILE': str(percorsi.get('INPUT_FILE') or '').strip(),
            'OUTPUT_DIR': str(p.get('OUTPUT_DIR') or '').strip(),
            'MANUAL_MODE': bool(p.get('MANUAL_MODE')),
            'XLSX_SHEET': str(p.get('XLSX_SHEET') or ''),
            'XLSX_TIME_COL': numero_colonna(p.get('XLSX_TIME_COL')),
            'XLSX_LAEQ_COL': numero_colonna(p.get('XLSX_LAEQ_COL')),
            'CSV_ENCODING': str(p.get('CSV_ENCODING') or 'latin-1'),
        }
        for nome in INTERI:
            valori[nome] = _intero(nome, p.get(nome))
        for nome in DECIMALI:
            valori[nome] = _decimale(nome, p.get(nome))
        return valori

    if chiave in ESTENSIONE_ALLUNGAMENTO:
        a = imp[chiave]
        valori = {'file2extend': str(percorsi.get('file2extend') or '').strip()}
        for nome in RISERVA[chiave]:
            if nome == 'Ttot':
                valori[nome] = _decimale('Durata minima', a.get(nome))
                if not math.isfinite(valori[nome]) or valori[nome] <= 0:
                    raise ValueError('Durata minima: serve un numero maggiore di zero.')
                continue
            # gli spazi contano: fanno parte dei nomi e del formato orario
            valori[nome] = str(a.get(nome) or '')
            if not valori[nome].strip():
                raise ValueError(f'{nome}: valore non indicato.')
        return valori

    foglio = imp['foglio']
    file_integrativo = str(percorsi.get('file_integrativo') or '').strip()

    if chiave == 'integrative_csv':
        g = imp['integrative_csv']
        return {
            'EXCEL_TRACCE_INTEGRATIVE': file_integrativo,
            'CSV_data_FILE': str(percorsi.get('CSV_data_FILE') or '').strip(),
            'FOGLIO_EXCEL': str(foglio.get('foglio') or ''),
            'COLONNA_ID_MISURA': numero_colonna(foglio.get('colonna_id')) - 1,
            'COLONNA_DESCRIZIONE': numero_colonna(foglio.get('colonna_descrizione')) - 1,
            'GRUPPI_MISURE': _gruppi(foglio, 0),
            'PONDERA_PER_TEMPO': bool(g.get('PONDERA_PER_TEMPO')),
            'TIPO_DEVIAZIONE_STANDARD': str(g.get('TIPO_DEVIAZIONE_STANDARD') or 'campione'),
            'GESTISCI_COLONNA_INDICE': bool(g.get('GESTISCI_COLONNA_INDICE')),
        }

    if chiave == 'integrative_rilievi':
        r = imp['integrative_rilievi']
        return {
            'EXCEL_MISURE_INTEGRATIVE': file_integrativo,
            'EXCEL_RILIEVI_FONOMETRICI':
                str(percorsi.get('EXCEL_RILIEVI_FONOMETRICI') or '').strip(),
            'FOGLIO_MISURE_INTEGRATIVE': str(foglio.get('foglio') or ''),
            # vuoto = foglio attivo, come None nello script
            'FOGLIO_RILIEVI_FONOMETRICI': str(r.get('FOGLIO_RILIEVI_FONOMETRICI') or '') or None,
            'COLONNA_ID_INTEGRATIVE': numero_colonna(foglio.get('colonna_id')),
            'COLONNA_ID_RILIEVI': numero_colonna(r.get('COLONNA_ID_RILIEVI')),
            'GRUPPI_MISURE': _gruppi(foglio, 1),
            'COLONNA_INIZIO_DESTINAZIONE': numero_colonna(r.get('COLONNA_INIZIO_DESTINAZIONE')),
            'SOVRASCRIVI_CELLE_ESISTENTI': bool(r.get('SOVRASCRIVI_CELLE_ESISTENTI')),
            'CREA_BACKUP': bool(r.get('CREA_BACKUP')),
        }

    raise ValueError(f'Utility sconosciuta: {chiave}')


# ---------------------------------------------------------------------------
# Controlli prima del lancio
# ---------------------------------------------------------------------------

def _fogli(percorso):
    """Nomi dei fogli di un .xlsx, oppure None se non si legge."""
    try:
        import openpyxl
        wb = openpyxl.load_workbook(percorso, read_only=True)
        nomi = list(wb.sheetnames)
        wb.close()
        return nomi
    except Exception:
        return None


def _controlla_foglio(percorso, foglio, descrizione, errori):
    if not percorso:
        errori.append(f'{descrizione}: file non indicato.')
        return
    if not os.path.isfile(percorso):
        errori.append(f'{descrizione} non trovato: {percorso}')
        return
    if foglio is None:
        return
    nomi = _fogli(percorso)
    if nomi is None:
        errori.append(f'{descrizione}: il file non si apre come foglio di calcolo.')
    elif foglio not in nomi:
        errori.append(f'{descrizione}: foglio «{foglio}» non trovato. '
                      f'Fogli presenti: {", ".join(nomi)}')


def _normalizza_id(valore):
    testo = str(valore if valore is not None else '').strip()
    try:
        numero = float(testo)
        if numero.is_integer():
            return str(int(numero))
    except ValueError:
        pass
    return testo


def _id_gia_presenti(valori):
    """ID del foglio integrativo che averaged_data.csv contiene già."""
    import pandas as pd
    tracce = pd.read_excel(valori['EXCEL_TRACCE_INTEGRATIVE'],
                           sheet_name=valori['FOGLIO_EXCEL'], header=None)
    colonna = valori['COLONNA_ID_MISURA']
    if colonna >= tracce.shape[1]:
        return []
    nel_foglio = {_normalizza_id(v) for v in tracce.iloc[:, colonna]
                  if not pd.isna(v) and str(v).strip()}
    csv = pd.read_csv(valori['CSV_data_FILE'])
    if 'ID' not in csv.columns:
        return []
    nel_csv = {_normalizza_id(v) for v in csv['ID'] if not pd.isna(v)}
    return sorted(nel_foglio & nel_csv, key=str)


def _orario(testo, formato):
    try:
        return datetime.strptime(testo, formato)
    except (TypeError, ValueError):
        raise ValueError(f'Orario {testo!r} non leggibile con il formato «{formato}».')


def _misura_csv(valori):
    """Durata della traccia .csv, letta come fa lo script. OUTPUT: vedi _misura_xlsx."""
    with open(valori['file2extend'], encoding='latin-1') as f:
        righe = f.read().splitlines()
    fine = next((i for i in range(2, len(righe)) if not righe[i].strip()), None)
    if fine is None:
        raise ValueError('Nella traccia manca la riga vuota che separa i dati dalle statistiche.')
    if righe[1].split(';')[0] != 'Time':
        raise ValueError('La prima colonna della traccia non è «Time»: formato non riconosciuto.')
    dati = righe[2:fine]
    if not dati:
        raise ValueError('La traccia non contiene righe di dati.')
    prima, ultima = (_orario(r.split(';')[0], valori['TIME_FMT']) for r in (dati[0], dati[-1]))
    durata = (ultima - prima).total_seconds()
    return durata, durata + 1, len(dati) == durata + 1, []


def _misura_xlsx(valori):
    """
    Durata della traccia .xlsx, letta come fa lo script.

    OUTPUT: (durata in s, passo fra i blocchi in s, righe a passo di 1 s, avvisi)
    """
    import openpyxl
    wb = openpyxl.load_workbook(valori['file2extend'])
    if valori['SHEET_NAME'] not in wb.sheetnames:
        raise ValueError(f'Foglio «{valori["SHEET_NAME"]}» non trovato. '
                         f'Fogli presenti: {", ".join(wb.sheetnames)}')
    ws = wb[valori['SHEET_NAME']]
    intestazioni = [str(c.value or '') for c in ws[1]]

    def colonna(testo):
        return next((i for i, h in enumerate(intestazioni, 1) if testo in h), None)

    tempo, tipo = colonna(valori['TIME_COL_HEADER']), colonna(valori['TIPO_COL_HEADER'])
    if tempo is None:
        raise ValueError(f'Colonna «{valori["TIME_COL_HEADER"]}» non trovata nel foglio '
                         f'«{valori["SHEET_NAME"]}».')
    ultima_riga = 1
    while ws.cell(row=ultima_riga + 1, column=tempo).value is not None:
        ultima_riga += 1
    if ultima_riga < 2:
        raise ValueError('La traccia non contiene righe di dati.')

    stop = tipo is not None \
        and ws.cell(row=ultima_riga, column=tipo).value == valori['STOP_MARKER']
    avvisi = []
    if not stop:
        avvisi.append(f'L\'ultima riga non è marcata «{valori["STOP_MARKER"]}»: verrà '
                      f'ripetuta in ogni copia come una riga di misura.')
    prima, ultima = (_orario(ws.cell(row=r, column=tempo).value, valori['TIME_FMT'])
                     for r in (2, ultima_riga))
    durata = (ultima - prima).total_seconds()
    passo = durata if stop else durata + 1
    righe = ultima_riga - 1 - (1 if stop else 0)
    return durata, passo, righe == passo, avvisi


def _minuti(secondi):
    return f'{secondi / 60:.1f}'.replace('.', ',') + ' min'


def _verifica_allungamento(chiave, valori, esito):
    """Controlli delle utility di allungamento: completa errori, avvisi, info, conferma."""
    errori, avvisi = esito['errori'], esito['avvisi']
    traccia, estensione = valori['file2extend'], ESTENSIONE_ALLUNGAMENTO[chiave]
    if not traccia:
        errori.append('Scegli la traccia da allungare (.csv o .xlsx).')
        return
    if not os.path.isfile(traccia):
        errori.append(f'Traccia non trovata: {traccia}')
        return
    if os.path.splitext(traccia)[1].lower() != estensione:
        errori.append(f'Questo script tratta solo tracce {estensione}.')
        return

    misura = _misura_csv if chiave == 'allungamento_csv' else _misura_xlsx
    try:
        durata, passo, regolare, note = misura(valori)
    except ValueError as errore:
        errori.append(str(errore))
        return
    except Exception as errore:
        errori.append(f'La traccia non si legge: {errore}')
        return
    if durata <= 0:
        errori.append('La durata della traccia risulta nulla o negativa: ha una sola riga, '
                      'oppure passa la mezzanotte.')
        return

    copie = math.ceil(valori['Ttot'] * 60 / durata)
    esito['info'].append(f'Durata attuale {_minuti(durata)} · copie da aggiungere: {copie} · '
                         f'durata finale {_minuti(copie * passo + durata)}.')
    avvisi.extend(note)
    if not regolare:
        avvisi.append('Le righe non sono tutte a distanza di 1 secondo: nelle copie gli orari '
                      'avanzano comunque di 1 secondo per riga.')
    if os.path.exists(traccia + '.bak'):
        avvisi.append(f'Esiste già {os.path.basename(traccia)}.bak: la traccia è '
                      f'probabilmente già stata allungata. La copia non verrà riscritta.')
    if durata >= valori['Ttot'] * 60:
        avvisi.append(f'La traccia dura già {_minuti(durata)}, almeno quanto richiesto: lo '
                      f'script aggiunge comunque altre copie.')
        esito['conferma'] = 'Allungare comunque la traccia?'


def verifica(chiave, imp, percorsi):
    """
    Controlli prima del lancio. Non cambiano niente: dicono cosa non va.

    OUTPUT: {'ok', 'errori': [...], 'avvisi': [...], 'info': [...],
             'duplicati': [...], 'conferma', 'valori': {...}}
            'conferma' è la domanda da confermare prima del lancio, o ''
    """
    esito = {'ok': False, 'errori': [], 'avvisi': [], 'info': [], 'duplicati': [],
             'conferma': '', 'valori': {}}
    try:
        valori = costanti(chiave, imp, percorsi)
    except ValueError as errore:
        esito['errori'].append(str(errore))
        return esito
    esito['valori'] = valori
    errori, avvisi = esito['errori'], esito['avvisi']

    if chiave == 'pulizia':
        ingresso = valori['INPUT_FILE']
        if not ingresso:
            errori.append('Scegli la traccia da pulire (.csv o .xlsx).')
        elif not os.path.isfile(ingresso):
            errori.append(f'Traccia non trovata: {ingresso}')
        elif os.path.splitext(ingresso)[1].lower() not in ('.csv', '.xlsx', '.xlsm'):
            errori.append('Estensione non supportata: usare .csv o .xlsx')
        if not valori['OUTPUT_DIR']:
            errori.append('Indica la cartella di output.')
        elif ingresso:
            uscita = os.path.join(valori['OUTPUT_DIR'], os.path.basename(ingresso))
            if os.path.abspath(os.path.dirname(ingresso)) == \
                    os.path.abspath(valori['OUTPUT_DIR']):
                errori.append('La cartella di output coincide con quella della traccia: '
                              'il file originale verrebbe sovrascritto.')
            elif os.path.exists(uscita):
                avvisi.append(f'{os.path.basename(uscita)} esiste già nella cartella '
                              f'di output e verrà sovrascritto.')

    elif chiave == 'integrative_csv':
        _controlla_foglio(valori['EXCEL_TRACCE_INTEGRATIVE'], valori['FOGLIO_EXCEL'],
                          'File delle misure integrative', errori)
        csv = valori['CSV_data_FILE']
        if not csv:
            errori.append('averaged_data.csv: percorso non indicato.')
        elif not os.path.isfile(csv):
            errori.append(f'averaged_data.csv non trovato: {csv}. Lo script aggiunge '
                          f'righe a un file esistente: esegui prima l\'analisi.')
        if not errori:
            try:
                esito['duplicati'] = _id_gia_presenti(valori)
            except Exception as errore:
                avvisi.append(f'Controllo dei duplicati non riuscito: {errore}')
            if esito['duplicati']:
                # lo script li salta: una riga doppia raddoppierebbe i minuti del compito.
                # Non c'e' quindi niente da confermare, basta dirlo
                avvisi.append(f'{len(esito["duplicati"])} ID sono già in averaged_data.csv '
                              f'({", ".join(esito["duplicati"])}) e non verranno aggiunti. '
                              f'Per aggiornarli cancella prima le righe esistenti.')

    elif chiave == 'integrative_rilievi':
        _controlla_foglio(valori['EXCEL_MISURE_INTEGRATIVE'],
                          valori['FOGLIO_MISURE_INTEGRATIVE'],
                          'File delle misure integrative', errori)
        _controlla_foglio(valori['EXCEL_RILIEVI_FONOMETRICI'],
                          valori['FOGLIO_RILIEVI_FONOMETRICI'],
                          'Rilievi fonometrici', errori)

    elif chiave in ESTENSIONE_ALLUNGAMENTO:
        _verifica_allungamento(chiave, valori, esito)

    esito['ok'] = not errori
    return esito


def copia_sicurezza(percorso):
    """
    Copia un file (averaged_data.csv, una traccia) in .bak prima che lo script
    lo modifichi, come le altre scritture dell'applicazione: la prima copia resta, cosi' l'originale non
    si perde rilanciando piu' volte. OUTPUT: percorso della copia, o ''.
    """
    if not percorso or not os.path.isfile(percorso):
        return ''
    copia = percorso + '.bak'
    if not os.path.exists(copia):
        shutil.copy2(percorso, copia)
    return copia


# ---------------------------------------------------------------------------
# Lancio
# ---------------------------------------------------------------------------

def esegui(chiave, cartella_vrr, valori, simulazione=False, su_evento=None):
    """
    Lancia runner_utility.py e inoltra l'output riga per riga.

    INPUT:  chiave      - una delle chiavi di FILE_SCRIPT
            valori      - costanti dello script (vedi costanti())
            simulazione - solo per la pulizia: nessun file scritto
            su_evento   - callback(evento) per le righe di log
    OUTPUT: {'ok', 'messaggio', 'durata'}
    """
    cfg = {'script': chiave, 'percorso_vrr': cartella_vrr, 'valori': valori,
           'simulazione': bool(simulazione)}
    descrittore, percorso_cfg = tempfile.mkstemp(prefix='utility_', suffix='.json')
    with os.fdopen(descrittore, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1, default=str)

    ambiente = dict(os.environ)
    ambiente['PYTHONUNBUFFERED'] = '1'
    ambiente['PYTHONIOENCODING'] = 'utf-8'

    ok, durata, ultimo_errore = None, 0, ''
    try:
        processo = subprocess.Popen(
            [sys.executable, '-u', RUNNER, percorso_cfg],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            cwd=CARTELLA_PROGETTO, env=ambiente,
            text=True, encoding='utf-8', errors='replace', bufsize=1)
    except OSError as errore:
        os.remove(percorso_cfg)
        return {'ok': False, 'messaggio': f'Avvio non riuscito: {errore}', 'durata': 0}

    try:
        for riga in processo.stdout:
            riga = riga.rstrip('\n')
            if not riga.strip():
                continue
            evento = _interpreta(riga)
            if evento.get('tipo') == 'fine':
                ok = bool(evento.get('ok'))
                durata = evento.get('durata', 0)
                continue
            if evento.get('livello') == 'error':
                ultimo_errore = evento.get('msg', '')
            if su_evento is not None:
                su_evento(evento)
    finally:
        processo.stdout.close()
        codice = processo.wait()
        try:
            os.remove(percorso_cfg)
        except OSError:
            pass

    if ok is None:
        ok = codice == 0
    messaggio = ('completato' if ok else (ultimo_errore or 'esecuzione non riuscita'))
    return {'ok': ok, 'messaggio': messaggio, 'durata': durata}


def _interpreta(riga):
    """Le righe non JSON sono comunque output dello script."""
    try:
        evento = json.loads(riga)
        if isinstance(evento, dict) and 'tipo' in evento:
            return evento
    except json.JSONDecodeError:
        pass
    return {'tipo': 'log', 'livello': 'info', 'msg': riga}

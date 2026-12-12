#! /usr/bin/env python3
"""
Generazione della relazione .docx.

La scrittura vera sta in runner/runner_relazione.py, che gira in un processo
separato e usa i write_docx dei due backend: i due progetti importano entrambi
un modulo chiamato 'config', con contenuti diversi, quindi non possono
convivere nello stesso interprete. Qui si lancia quel processo, si traducono le
righe JSON che scrive in eventi per l'interfaccia e si raccoglie l'esito.

La chiamata e' sincrona (la si fa partire da un thread del ponte), ma l'output
del runner si legge riga per riga mentre arriva, come in core/esecuzione.py:
cosi' il log della pagina segue la scrittura in tempo reale invece di
ricevere tutto alla fine.
"""

import json
import os
import subprocess
import sys

CARTELLA_PROGETTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER = os.path.join(CARTELLA_PROGETTO, 'runner', 'runner_relazione.py')

DISPONIBILE = True

NOME_DOCUMENTO = {'rumore': 'Relazione_RUM.docx', 'vibrazioni': 'Relazione_VIB.docx'}


def genera(cfg, su_evento=None):
    """
    Scrive la relazione di un ramo lanciando il runner.

    INPUT:  cfg       - configurazione del runner (vedi runner_relazione.py)
            su_evento - callback opzionale per gli eventi di avanzamento
    OUTPUT: {'ok', 'documento', 'messaggio', 'log': [...]}
    """
    ramo = cfg.get('ramo', 'rumore')
    ambiente = dict(os.environ)
    ambiente['PYTHONUNBUFFERED'] = '1'
    # senza questo i backend che stampano caratteri accentati possono fallire
    # quando stdout non e' un terminale
    ambiente['PYTHONIOENCODING'] = 'utf-8'

    percorso_cfg = _scrivi_configurazione(cfg)
    try:
        processo = subprocess.Popen(
            [sys.executable, '-u', RUNNER, percorso_cfg],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            cwd=CARTELLA_PROGETTO, env=ambiente,
            text=True, encoding='utf-8', errors='replace', bufsize=1)
    except OSError as errore:
        _rimuovi(percorso_cfg)
        return {'ok': False, 'documento': '', 'log': [],
                'messaggio': f'Avvio del generatore non riuscito: {errore}'}

    try:
        # le righe si consumano man mano che il runner le scrive
        esito = _raccogli(processo.stdout, ramo, su_evento)
    finally:
        processo.stdout.close()
        codice = processo.wait()
        _rimuovi(percorso_cfg)

    if esito['ok'] is None:
        esito['ok'] = codice == 0
        esito['messaggio'] = _messaggio(esito['ok'], esito['documento'], esito['messaggio'])
    return esito


def _rimuovi(percorso):
    try:
        os.remove(percorso)
    except OSError:
        pass


def _messaggio(ok, documento, ultimo_errore):
    if ok:
        return f'documento scritto in {documento}' if documento else 'documento scritto'
    return ultimo_errore or 'scrittura non riuscita'


def _raccogli(righe, ramo, su_evento):
    """
    Righe di stdout del runner -> esito e registro, inoltrando ogni evento
    appena la riga arriva.

    OUTPUT: {'ok', 'documento', 'messaggio', 'log'}; 'ok' e' None se il runner
            non ha scritto l'evento di fine (lo decide allora il codice d'uscita).

    Gli eventi 'avvio' e 'passo' non vengono inoltrati come sono: la schermata
    del log li userebbe per ridisegnare l'elenco dei passi dell'analisi, che qui
    non c'entra. L'avanzamento diventa quindi una riga di registro.
    """
    ok = None
    documento = ''
    registro = []
    ultimo_errore = ''

    def inoltra(evento):
        registro.append(evento)
        if su_evento is not None:
            su_evento(evento)

    for riga in righe:
        riga = riga.strip()
        if not riga:
            continue
        evento = _interpreta(riga, ramo)
        tipo = evento.get('tipo')

        if tipo == 'fine':
            ok = bool(evento.get('ok'))
            documento = evento.get('documento', '')
        elif tipo == 'avvio':
            continue
        elif tipo == 'passo':
            if evento.get('stato') == 'corso':
                inoltra({'tipo': 'log', 'livello': 'info', 'pipeline': ramo,
                         'msg': f'▸ relazione {ramo}: {evento.get("nome", "")}'})
            elif evento.get('stato') == 'errore':
                ultimo_errore = evento.get('msg', '') or ultimo_errore
                inoltra({'tipo': 'log', 'livello': 'error', 'pipeline': ramo,
                         'msg': f'✕ relazione {ramo}: {evento.get("nome", "")} '
                                f'{evento.get("msg", "")}'.rstrip()})
        elif tipo == 'log':
            if evento.get('livello') == 'error':
                ultimo_errore = evento.get('msg', '')
            inoltra(evento)

    # con ok None il messaggio provvisorio e' l'ultimo errore: genera() lo
    # completa quando conosce il codice d'uscita
    messaggio = ultimo_errore if ok is None else _messaggio(ok, documento, ultimo_errore)
    return {'ok': ok, 'documento': documento, 'messaggio': messaggio,
            'log': registro}


def _interpreta(riga, ramo):
    """Tutto cio' che non e' JSON valido e' comunque output del backend."""
    try:
        evento = json.loads(riga)
        if isinstance(evento, dict) and 'tipo' in evento:
            evento.setdefault('pipeline', ramo)
            return evento
    except json.JSONDecodeError:
        pass
    return {'tipo': 'log', 'livello': 'info', 'msg': riga, 'pipeline': ramo}


def _scrivi_configurazione(cfg):
    import tempfile
    descrittore, percorso = tempfile.mkstemp(prefix='relazione_', suffix='.json')
    with os.fdopen(descrittore, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1, default=str)
    return percorso


def stato(template, frontespizio='', output=''):
    """
    Descrive se e cosa si puo' generare, per il messaggio dell'interfaccia.

    OUTPUT: {'disponibile', 'messaggio', 'template_presente', 'frontespizio_presente'}
    """
    template_presente = bool(template) and os.path.exists(template)
    frontespizio_presente = bool(frontespizio) and os.path.exists(frontespizio)

    if not template_presente:
        messaggio = f'Modello non trovato: {template or "(non impostato)"}'
    elif not frontespizio_presente:
        messaggio = f'Frontespizio non trovato: {frontespizio or "(non impostato)"}'
    else:
        messaggio = f'Pronto a scrivere {os.path.basename(output or "")}'
    return {'disponibile': template_presente and frontespizio_presente,
            'messaggio': messaggio,
            'template_presente': template_presente,
            'frontespizio_presente': frontespizio_presente}

#! /usr/bin/env python3
"""
Nomi dei PDF salvati in output/allegati/, per il rumore e per le vibrazioni.

E' l'unico punto da modificare per cambiarli: non dipendono dai nomi dei fogli
di calcolo da cui i PDF vengono esportati, e non compaiono nell'interfaccia.

- scrivere il nome completo di estensione .pdf, senza cartelle;
- nello stesso ramo usare nomi diversi, altrimenti un PDF sovrascrive l'altro;
- dopo una modifica, i PDF gia' esportati con un nome personalizzato precedente
  (per le vibrazioni con qualunque nome precedente) restano in allegati/ e
  vanno eliminati a mano.
"""

# ---- Rumore ----
PDF_VR8H_AGGIORNATO = 'ALL3_Schede_HEG.pdf'  # da VR8h_totale_aggiornato.xlsx
PDF_RILIEVI = 'ALL1_Rilievi_Fonometrici.pdf'             # da Rilievi_Fonometrici.xlsx

# ---- Vibrazioni ----
PDF_VR_VIB = 'ALL1_Schede_HEG_Vibrazioni.pdf'                           # da VR_VIB.xlsx
PDF_MISURE_HAV = 'ALL2a_rilievi_vibrometrici_WBV.pdf'                # da misureVIB.xlsx, foglio HAV
PDF_MISURE_WBV = 'ALL2b_rilievi_vibrometrici_WBV.pdf'                # da misureVIB.xlsx, foglio WBV
PDF_DATI_COSTRUTTORI = 'ALL2c_datiCostruttori.pdf'                  # da datiCostr.xlsx

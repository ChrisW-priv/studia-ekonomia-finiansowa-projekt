# Projekt zaliczeniowy – ekonomia finansowa

Projekt grupowy na zaliczenie przedmiotu (kurs 2600-zrz1ef_2026z_cw_gr1). Termin: **15 grudnia 2026, 23:55**.

## Opis zadania

- Forma: raport lub prezentacja, przesyłane jako **PDF**; obliczenia jako **Excel lub kod**
- Podpisanie przez wszystkich członków zespołu na 1 stronie (razem z nr grupy ćwiczeniowej 1/2 i indeksami)
- Projekt przesyła jedna osoba za zespół

### Założenia projektu

- Wybieramy 10 spółek notowanych na giełdzie (mogą być z różnych krajów, giełd, sektorów, ale mogą też z jednego)
- Opisujemy i charakteryzujemy rynki, kraje, w których notowane są spółki; opisujemy sektory, do których należą (informacje ogólne, ryzyka prowadzenia działalności, szanse na przyszłość, konkurencyjność, wskaźniki giełdowe dotyczące sektorów)
- Charakteryzujemy spółki (jak długo są na rynku, jaką działalność prowadzą, szanse na rozwój i ryzyka prowadzenia działalności, wyniki finansowe w ostatnich 3 latach, w jakich indeksach są notowane i inne informacje, które uznacie za ważne)
- Dane finansowe możecie Państwo przedstawić w formie tabeli i porównać
- Liczymy stopy zwrotu na ostatni rok i miesięczne za ostatnie 5 lat i przedstawiamy na wykresach, dla notowań dziennych z ostatniego roku starcie się państwo wytłumaczyć zmiany
- Obliczamy modele **CAPM** i **APT** dla każdej ze spółek
- Wybieramy zdarzenie i wykonujemy analizę zdarzenia (**event study**) dla każdej ze spółek
- Liczymy **VaR 95% i 99%** dla każdej spółki – wartość portfela umownego **100 000**
- Sprawdzamy czy spółka posiada rating / ocenę **ESG**, jeśli tak, czy ta wartość się zmieniała w ostatnich latach

### Spółki wybrane

| Nazwa           | Ticker |
| --------------- | ------ |
| Orlen           | PKN    |
| CEZ             | CEZ    |
| PGE             | PGE    |
| Tauron          | TPE    |
| Enea            | ENA    |
| Polenergia      | PEP    |
| Kogeneracja     | KGN    |
| Onde            | OND    |
| Columbus Energy | CLC    |
| ML System       | MLS    |

Także wypisane [w tabeli w pliku](docs/sp%C3%B3%C5%82ki.tsv)

## Jak zbudować raport

Raport istnieje w dwóch wersjach.

**1. Notebook (do pokazania w JupyterLab)** – źródłem jest `src/report.py`.

```bash
task nb     # tworzy/synchronizuje src/report.ipynb z report.py
task lab    # otwórz report.ipynb w JupyterLab
```

Edytuj zawsze `report.py`, jupyter notebook to tylko vizualna prezentacja; plik `.ipynb` nie jest w gitcie.

**2. PDF (do oddania)** – wymaga zainstalowanego LaTeX-a.

```bash
task report:build   # tworzy report/Raport.pdf
task report:clean   # usuwa pliki tymczasowe
```

Treść raportu jest w `report/src/*.tex`

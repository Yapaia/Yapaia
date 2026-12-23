// g++ -std=c++17 -Wall -Wextra -Werror tests/test_kalibriertabelle.cpp -o /tmp/t && /tmp/t
#include "../kalibriertabelle.h"
#include <cstdlib>
#include <iostream>
using namespace waterlevel;
#define PRUEFE(x) do { if (!(x)) { std::cerr << "FEHLER Zeile " << __LINE__ << ": " #x "\n"; std::exit(1); } } while (0)
static bool nah(float a, float b) { return std::fabs(a - b) < 0.01f; }

int main() {
  Tabelle t{};
  PRUEFE(std::isnan(liter(t, 100)) && als_text(t) == "leer");
  PRUEFE(setze_punkt(t, 0, NAN) == Ergebnis::KEIN_MESSWERT);
  PRUEFE(setze_punkt(t, 0, 1000) == Ergebnis::NEU);
  PRUEFE(std::isnan(liter(t, 1000)));
  // Verwinkelt: unten schmal (10 l auf 1000), oben breit (90 l auf 1000); Reihenfolge egal
  PRUEFE(setze_punkt(t, 100, 3000) == Ergebnis::NEU);
  PRUEFE(setze_punkt(t, 10, 2000) == Ergebnis::NEU);
  PRUEFE(nah(liter(t, 1500), 5) && nah(liter(t, 2500), 55) && nah(liter(t, 2000), 10));
  PRUEFE(nah(prozent(t, 2000), 10) && nah(hoehe(t, 2000, 50), 25));
  // Außerhalb begrenzt
  PRUEFE(nah(liter(t, 0), 0) && nah(liter(t, 9999), 100) && nah(hoehe(t, 9999, 50), 50));
  // Unpassende Rohwerte ändern nichts
  PRUEFE(setze_punkt(t, 50, 1900) == Ergebnis::NICHT_STEIGEND);
  PRUEFE(setze_punkt(t, 50, 3000) == Ergebnis::NICHT_STEIGEND);
  PRUEFE(setze_punkt(t, 10, 3500) == Ergebnis::NICHT_STEIGEND);
  PRUEFE(anzahl(t) == 3 && nah(p_roh(t, 1), 2000));
  // Ersetzen, Löschen
  PRUEFE(setze_punkt(t, 10, 2100) == Ergebnis::ERSETZT && anzahl(t) == 3);
  PRUEFE(als_text(t) == "0=1000; 10=2100; 100=3000");
  PRUEFE(loesche_punkt(t, 10) && !loesche_punkt(t, 10) && anzahl(t) == 2);
  PRUEFE(nah(liter(t, 2000), 50));
  // Voll, Textlänge, defekter Speicher
  Tabelle v{};
  for (int i = 0; i < MAX_PUNKTE; i++) PRUEFE(setze_punkt(v, 100.5f + i * 10, 1000000 + i * 1000) == Ergebnis::NEU);
  PRUEFE(setze_punkt(v, 500, 2000000) == Ergebnis::TABELLE_VOLL);
  PRUEFE(setze_punkt(v, 100.5f, 999000) == Ergebnis::ERSETZT);
  PRUEFE(als_text(v).size() <= 250);
  v[0] = 77;
  PRUEFE(std::isnan(liter(v, 1000000)));
  v[0] = NAN;
  PRUEFE(anzahl(v) == 0);
  std::cout << "Alle Tests bestanden\n";
}

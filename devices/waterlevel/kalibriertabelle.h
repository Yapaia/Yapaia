// Kalibriertabelle Rohwert → Liter für beliebig geformte Tanks.
//
// Reines C++ ohne ESPHome, damit sich die Logik am PC testen lässt
// (tests/test_kalibriertabelle.cpp). Die Punkte sind nach Litern sortiert; der
// Rohwert muss mit der Wassermenge steigen (beim ESP32-S3 der Fall).
#pragma once

#include <array>
#include <cmath>
#include <cstdio>
#include <string>

namespace waterlevel {

static constexpr int MAX_PUNKTE = 16;

// Anzahl, danach je Punkt Liter und Rohwert. Ein Standardtyp statt eigener Struktur,
// weil ESPHome „globals“ vor den eigenen Includes anlegt und den Typ sonst nicht
// kennt. In waterlevel.yaml steht derselbe Typ: std::array<float, 33>.
using Tabelle = std::array<float, 1 + 2 * MAX_PUNKTE>;

inline float &p_liter(Tabelle &t, int i) { return t[1 + 2 * i]; }
inline float &p_roh(Tabelle &t, int i) { return t[2 + 2 * i]; }
inline float p_liter(const Tabelle &t, int i) { return t[1 + 2 * i]; }
inline float p_roh(const Tabelle &t, int i) { return t[2 + 2 * i]; }

enum class Ergebnis { NEU, ERSETZT, KEIN_MESSWERT, TABELLE_VOLL, NICHT_STEIGEND };

inline int anzahl(const Tabelle &t) {
  return t[0] >= 0 && t[0] <= MAX_PUNKTE ? static_cast<int>(t[0]) : 0;
}

// Punkt einsortieren. Gleiche Literzahl (± 0,05 l) ersetzt den alten Punkt.
// Passt der Rohwert nicht zwischen seine Nachbarn, bleibt die Tabelle unverändert.
inline Ergebnis setze_punkt(Tabelle &t, float liter, float roh) {
  if (!std::isfinite(liter) || !std::isfinite(roh) || liter < 0)
    return Ergebnis::KEIN_MESSWERT;
  const int n = anzahl(t);
  int i = 0;
  while (i < n && p_liter(t, i) < liter - 0.05f)
    i++;
  const bool ersetzen = i < n && std::fabs(p_liter(t, i) - liter) <= 0.05f;
  const int danach = ersetzen ? i + 1 : i;
  if (!ersetzen && n == MAX_PUNKTE)
    return Ergebnis::TABELLE_VOLL;
  if ((i > 0 && roh <= p_roh(t, i - 1)) || (danach < n && roh >= p_roh(t, danach)))
    return Ergebnis::NICHT_STEIGEND;
  if (!ersetzen) {
    for (int k = n; k > i; k--)
      p_liter(t, k) = p_liter(t, k - 1), p_roh(t, k) = p_roh(t, k - 1);
    t[0] = n + 1;
  }
  p_liter(t, i) = liter;
  p_roh(t, i) = roh;
  return ersetzen ? Ergebnis::ERSETZT : Ergebnis::NEU;
}

// Punkt mit dieser Literzahl entfernen; false, wenn es keinen gibt.
inline bool loesche_punkt(Tabelle &t, float liter) {
  const int n = anzahl(t);
  for (int i = 0; i < n; i++) {
    if (std::fabs(p_liter(t, i) - liter) > 0.05f)
      continue;
    for (int k = i; k < n - 1; k++)
      p_liter(t, k) = p_liter(t, k + 1), p_roh(t, k) = p_roh(t, k + 1);
    t[0] = n - 1;
    return true;
  }
  return false;
}

// Zwischen den Punkten linear, außerhalb auf den ersten/letzten Punkt begrenzt.
// NAN, solange weniger als zwei Punkte da sind.
inline float liter(const Tabelle &t, float roh) {
  const int n = anzahl(t);
  if (n < 2 || !std::isfinite(roh))
    return NAN;
  if (roh <= p_roh(t, 0))
    return p_liter(t, 0);
  for (int i = 1; i < n; i++) {
    const float ra = p_roh(t, i - 1), rb = p_roh(t, i);
    const float la = p_liter(t, i - 1), lb = p_liter(t, i);
    if (roh <= rb)
      return la + (roh - ra) / (rb - ra) * (lb - la);
  }
  return p_liter(t, n - 1);
}

// Anteil der Wassermenge; der letzte Punkt gilt als voll.
inline float prozent(const Tabelle &t, float roh) {
  const float l = liter(t, roh);
  return std::isnan(l) ? NAN : l / p_liter(t, anzahl(t) - 1) * 100.0f;
}

// Wasserhöhe über dem ersten Punkt: linear im Rohwert, unabhängig von der Tankform.
inline float hoehe(const Tabelle &t, float roh, float hoehe_voll) {
  const int n = anzahl(t);
  if (n < 2 || !std::isfinite(roh))
    return NAN;
  const float a = p_roh(t, 0), b = p_roh(t, n - 1);
  const float x = (roh - a) / (b - a);
  return (x < 0 ? 0 : x > 1 ? 1 : x) * hoehe_voll;
}

// „0=21000; 10=24500“ (Liter=Rohwert) – Home Assistant erlaubt höchstens 255 Zeichen.
inline std::string als_text(const Tabelle &t) {
  const int n = anzahl(t);
  if (n == 0)
    return "leer";
  std::string s;
  for (int i = 0; i < n; i++) {
    char b[40];
    snprintf(b, sizeof(b), "%s%.4g=%.0f", i ? "; " : "", p_liter(t, i), p_roh(t, i));
    s += b;
  }
  return s.size() > 250 ? s.substr(0, 247) + "..." : s;
}

inline const char *meldung(Ergebnis e) {
  switch (e) {
    case Ergebnis::NEU: return "Punkt gespeichert";
    case Ergebnis::ERSETZT: return "Punkt ersetzt";
    case Ergebnis::KEIN_MESSWERT: return "Abgelehnt: noch kein Messwert";
    case Ergebnis::TABELLE_VOLL: return "Abgelehnt: Tabelle voll";
    default: return "Abgelehnt: Rohwert passt nicht zwischen die Nachbarpunkte";
  }
}

}  // namespace waterlevel

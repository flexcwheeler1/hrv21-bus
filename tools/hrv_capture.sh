#!/usr/bin/env bash
# Interaktiver Mitschnitt fuer die HRV 21.
# Aufruf:  ./hrv_capture.sh NAME [ANZAHL_DRUECKE] [FENSTER_SEKUNDEN]
# Kurzer Einzeldruck (Analyzer bricht nach ~5 s ab):  ./hrv_capture.sh p1 1 3
# Langer Lauf:                                        ./hrv_capture.sh zyklus 4 10
# Ablauf: Startstufe eingeben, ENTER, Countdown 3-2-1 (noch ohne Aufnahme), dann
#         startet die Aufnahme; bei "JETZT" Taste am Geraet druecken (ENTER ist optional).
# Ergebnis: captures/NAME.sr, NAME.marks, NAME.log (oder HRV_OUT=Ordner)
set -u
export LC_ALL=C               # Dezimalpunkt statt Komma
name=${1:?Name angeben, z.B. p1}
presses=${2:-1}
window=${3:-3}                    # Sekunden Zeit pro Druck (min. 3)
[ "$window" -lt 3 ] && window=3
lead=${LEAD:-1}                   # Sekunden Aufnahme vor dem ersten JETZT
tail=${TAIL:-1}                   # Sekunden Aufnahme nach dem letzten Fenster
dur=$(( lead + presses*window + tail ))
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
outdir="${HRV_OUT:-$here/../captures}"
mkdir -p "$outdir"
out="$outdir/$name.sr"; marks="$outdir/$name.marks"; logf="$outdir/$name.log"
: > "$marks"

echo "Mitschnitt: $out  (${dur}s, 1 MHz)"
[ "$dur" -gt 6 ] && echo "ACHTUNG: laenger als ~5 s, der Analyzer bricht dann evtl. ab."
read -rp "Aktuelle Stufe/Sollwert am Geraet (Notiz): " stage0
echo "start=$stage0 presses=$presses window=$window" >> "$marks"
read -rp "ENTER startet den Countdown ..." _
for i in 3 2 1; do printf "\rStart in %d ... " "$i"; sleep 1; done
printf "\rAUFNAHME LAEUFT          \n"

setsid sigrok-cli -d fx2lafw --config samplerate=1M --time "${dur}s" -o "$out" </dev/null >/dev/null 2>"$logf" &
pid=$!
t0=$(date +%s.%N)
now() { awk -v a="$(date +%s.%N)" -v b="$t0" 'BEGIN{printf "%.2f", a-b}'; }

for ((k=1; k<=presses; k++)); do
    target=$(( lead + (k-1)*window ))
    while :; do
        el=$(now)
        left=$(awk -v t="$target" -v e="$el" 'BEGIN{printf "%.2f", t-e}')
        if awk -v l="$left" 'BEGIN{exit !(l<=0)}'; then break; fi
        printf "\rDruck %d/%d in %4.1f s   " "$k" "$presses" "$left"
        sleep 0.05
    done
    printf "\r>>> JETZT TASTE DRUECKEN (%d/%d)           \n" "$k" "$presses"
    echo "jetzt_$k=$(now)" >> "$marks"
    # ENTER ist optional, nur ein Hinweis auf den tatsaechlichen Zeitpunkt
    read -rs -t $(( window - 1 )) _ && echo "enter_$k=$(now)" >> "$marks"
done
echo "Warte auf Ende der Aufnahme ..."
wait "$pid"
cat "$logf"
echo "Fertig: $out"

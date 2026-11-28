#!/usr/bin/env bash
# Layered verification gate. Prints ONE line; details in target/verify/.
#   scripts/verify.sh                 all discovered tier stages
#   scripts/verify.sh --quick         smoke + unit (if present)
#   scripts/verify.sh --tier t1,t2    comma-separated tiers
#   scripts/verify.sh --only stage... cherry-pick stages (see --list)
#   scripts/verify.sh --match PAT     pytest -k pattern
#   scripts/verify.sh --failed        re-run last failures
#   scripts/verify.sh --list          stage<TAB>tier
#   scripts/verify.sh --status        last one-line result
#   scripts/verify.sh --report        markdown report
# Exit: 0 pass, 1 fail, 2 usage.
set -uo pipefail
cd "$(dirname "$0")/.."
OUT=target/verify
mkdir -p "$OUT"
PYTHON_BIN="${PYTHON:-$(command -v python3 2>/dev/null || command -v python 2>/dev/null || echo python3)}"

pytest_base() {
  if command -v uv >/dev/null 2>&1; then
    echo "uv run pytest"
  else
    echo "$PYTHON_BIN -m pytest"
  fi
}

PYTEST="$(pytest_base)"

TIER_DIRS=(smoke unit integration system contract perf stress torture security)

all_stages() {
  local t f b count
  for t in "${TIER_DIRS[@]}"; do
    [ -d "tests/$t" ] || continue
    count=0
    for f in tests/"$t"/test_*.py tests/"$t"/*_test.py; do
      [ -e "$f" ] || continue
      b=$(basename "$f"); b="${b%.*}"
      echo -e "${t}:${b}\t${t}"
      count=$((count + 1))
    done
    if [ "$count" -eq 0 ]; then
      if [ -n "$(find "tests/$t" -maxdepth 1 -name '*.py' -not -name '__init__.py' -print -quit 2>/dev/null)" ]; then
        echo -e "${t}\t${t}"
      fi
    fi
  done
}

stage_tier() {
  all_stages | awk -F'\t' -v s="$1" '$1==s{print $2; exit}'
}

cmd_for() {
  local s="$1" m="${2:-}"
  local tier="${s%%:*}" name="${s#*:}"
  case "$s" in
    *:*)
      local target=""
      target=$(ls "tests/$tier/$name".py "tests/$tier/${name}.py" 2>/dev/null | head -n1)
      [ -n "$target" ] || return 1
      echo "$PYTEST -q -rs \"$target\" ${m:+-k \"$m\"}"
      ;;
    *)
      [ -d "tests/$s" ] || return 1
      echo "$PYTEST -q -rs \"tests/$s\" ${m:+-k \"$m\"}"
      ;;
  esac
}

line() {
  [ -f "$OUT/summary.tsv" ] || { echo "NORUN"; return; }
  local n p f secs
  n=$(wc -l <"$OUT/summary.tsv")
  f=$(grep -c $'\tFAIL\t' "$OUT/summary.tsv" || true)
  p=$((n - f))
  secs=$(awk -F'\t' '{s+=$4} END{print s+0}' "$OUT/summary.tsv")
  if [ "$f" -eq 0 ]; then
    echo "PASS $p/$n ${secs}s"
  else
  echo "FAIL $f/$n: $(awk -F'\t' '$3=="FAIL"{printf "%s ",$1}' "$OUT/summary.tsv")-> $OUT/<stage>/fail.txt"
  fi
}

write_reports() {
  [ -f "$OUT/summary.tsv" ] || return
  local status_line
  status_line=$(line)
  {
    echo "# Verification Report"
    echo ""
    echo "**Result:** \`$status_line\`"
    echo ""
    echo "| Stage | Tier | Status | Time (s) |"
    echo "|---|---|---|---|"
    awk -F'\t' '{printf "| `%s` | `%s` | **%s** | %s |\n", $1, $2, $3, $4}' "$OUT/summary.tsv"
  } >"$OUT/report.md"
}

mode=full
stages=()
tiers_csv=""
match_pat=""

while [ $# -gt 0 ]; do
  case "$1" in
    --quick) mode=tier; tiers_csv="smoke,unit"; shift ;;
    --tier)  mode=tier; tiers_csv="${2:-}"; shift 2 ;;
    --failed) mode=failed; shift ;;
    --list)   all_stages; exit 0 ;;
    --status) line; exit 0 ;;
    --report) [ -f "$OUT/report.md" ] && cat "$OUT/report.md" || line; exit 0 ;;
    --match)  match_pat="${2:-}"; shift 2 ;;
    --only)
      mode=only
      shift
      while [ $# -gt 0 ] && [[ "$1" != --* ]]; do stages+=("$1"); shift; done
      ;;
    *)
      sed -n '2,12p' "$0"
      exit 2
      ;;
  esac
done

case $mode in
  full)
    while IFS= read -r line_stg; do
      [ -n "$line_stg" ] && stages+=("$line_stg")
    done < <(all_stages | cut -f1)
    ;;
  tier)
    while IFS= read -r line_stg; do
      [ -n "$line_stg" ] && stages+=("$line_stg")
    done < <(all_stages | awk -F'\t' -v tl=",$tiers_csv," 'index(tl, ","$2",")>0{print $1}')
    ;;
  failed)
    while IFS= read -r line_stg; do
      [ -n "$line_stg" ] && stages+=("$line_stg")
    done < <(awk -F'\t' '$3=="FAIL"{print $1}' "$OUT/summary.tsv" 2>/dev/null || true)
    [ ${#stages[@]} -eq 0 ] && { echo "PASS 0/0 0s"; exit 0; }
    ;;
esac

[ ${#stages[@]} -eq 0 ] && { echo "no stages matched (try --list)"; exit 2; }

new=$(mktemp)
for s in "${stages[@]}"; do
  c=$(cmd_for "$s" "$match_pat") || { echo "unknown stage: $s (try --list)"; rm -f "$new"; exit 2; }
  tr=$(stage_tier "$s")
  [ -z "$tr" ] && tr="${s%%:*}"
  d="$OUT/${s//:/_}"
  rm -rf "$d"
  mkdir -p "$d"
  t0=$SECONDS
  if bash -c "$c" >"$d/log" 2>&1; then
    st=PASS
  else
    st=FAIL
  fi
  echo "$st" >"$d/status"
  if [ "$st" = FAIL ]; then
    {
      grep -E '^(error|warning|FAIL|FAILED|E   )(\[|:| )|panicked at|^test .* FAILED|^failures:|^--- FAIL:|^AssertionError' "$d/log" || tail -n 25 "$d/log"
    } | awk '!seen[$0]++' | head -40 >"$d/fail.txt"
  fi
  printf '%s\t%s\t%s\t%d\n' "$s" "$tr" "$st" $((SECONDS - t0)) >>"$new"
done

if [ "$mode" = full ] || [ ! -f "$OUT/summary.tsv" ]; then
  sort -u -k1,1 "$new" >"$OUT/summary.tsv"
else
  {
    grep -vFf <(printf '%s\t\n' "${stages[@]}") "$OUT/summary.tsv" 2>/dev/null || true
    cat "$new"
  } | sort -u -k1,1 >"$OUT/summary.tsv.tmp"
  mv "$OUT/summary.tsv.tmp" "$OUT/summary.tsv"
fi
rm -f "$new"
write_reports
r=$(line)
echo "${r%% *}" >"$OUT/STATUS"
echo "$r"
[ "${r%% *}" = PASS ]
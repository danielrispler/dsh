# truce's hook launcher, run by bash (Git Bash on Windows): bash run.sh hook|read
# Passes the hook event on stdin to core/truce.py with a working Python 3.
# `read` first drops every event that isn't a Read of a SKILL.md, without starting Python.
# On Windows it tries python3, python, then py -3, skipping the Microsoft Store aliases in WindowsApps.
input=$(cat)
if [ "$1" = read ]; then
  case "$input" in
    *'/SKILL.md"'* | *'\\SKILL.md"'*) ;;
    *) exit 0 ;;
  esac
fi
core="$(dirname "$0")/../core/truce.py"
case "$OSTYPE" in
  msys* | cygwin* | win32*)
    for candidate in python3 python "py -3"; do
      set -- $candidate
      found=$(command -v "$1") || continue
      case "$found" in *WindowsApps*) continue ;; esac
      printf '%s' "$input" | "$@" "$core" hook
      exit $?
    done
    echo "truce: no Python 3 found (tried python3, python, py -3)" >&2
    exit 0
    ;;
  *)
    printf '%s' "$input" | python3 "$core" hook
    ;;
esac

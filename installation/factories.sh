# Run from the repository root before reading any assignments.
python3 -B installation/modes/build.py || exit 1
factory_name() {
  jq -er '.agent | select(test("^[a-z][a-z0-9-]*$"))' "${1%/*}/profile.json"
}

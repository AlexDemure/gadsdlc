# Stable Coder and Authentik names for factories/<client>/<product>/<mode>.
factory_name() {
  local path=${1#factories/}
  path=${path%/configuration/access.json}
  if [[ $path =~ ^[a-z][a-z0-9-]*$ ]]; then
    printf '%s\n' "$path"
  elif [[ $path =~ ^([a-z][a-z0-9-]*)/([a-z][a-z0-9-]*)/([a-z][a-z0-9-]*)$ ]]; then
    printf '%s-%s-%s\n' "${BASH_REMATCH[3]}" "${BASH_REMATCH[1]}" "${BASH_REMATCH[2]}"
  else
    echo "Неизвестный путь фабрики $1" >&2
    return 1
  fi
}

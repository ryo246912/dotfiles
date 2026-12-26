% keychain, mac, secrets

# Store or update a secret in macOS Keychain (hidden password prompt; -w must be last)

printf 'Account name: ' >&2
IFS= read -r account_name && [ -n "$account_name" ] &&
security add-generic-password -a "$account_name" -s "keychain-cli" -U -w

# Get a secret from macOS Keychain (prints the secret to stdout)

printf 'Account name: ' >&2
IFS= read -r account_name && [ -n "$account_name" ] &&
security find-generic-password -s "keychain-cli" -a "$account_name" -w

# Delete a secret from macOS Keychain

printf 'Account name: ' >&2
IFS= read -r account_name && [ -n "$account_name" ] &&
security delete-generic-password -a "$account_name" -s "keychain-cli"

# Show metadata for one matching item (not an account list)

security find-generic-password -s "keychain-cli"

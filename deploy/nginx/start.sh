#!/bin/sh
set -eu

if ! printf '%s\n' "$DEPLOY_DOMAIN" | grep -Eq '^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z0-9]([a-z0-9-]*[a-z0-9])?$'; then
    echo 'DEPLOY_DOMAIN must be a lowercase hostname, such as devpulse.example.com.' >&2
    exit 1
fi

certificate_dir="/etc/letsencrypt/live/$DEPLOY_DOMAIN"
template=http
if [ -s "$certificate_dir/fullchain.pem" ] && [ -s "$certificate_dir/privkey.pem" ]; then
    template=https
fi

envsubst '${DEPLOY_DOMAIN}' < "/etc/nginx/devpulse/$template.conf.template" > /etc/nginx/conf.d/default.conf
exec nginx -g 'daemon off;'

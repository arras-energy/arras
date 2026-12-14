#!/bin/bash
# Starts the Arras Energy page server container (arras.service, 16.32).
# At first boot, makes the session token (/etc/arras/token.env, root only) and
# writes the page URL with the token to /etc/arras/url (root only).
set -euo pipefail

# shellcheck source=/dev/null
. /etc/arras/image
: "${ARRAS_IMAGE:?/etc/arras/image sets no ARRAS_IMAGE}"
port=8070

umask 077
if [ ! -s /etc/arras/token.env ]; then
    token=$(python3 -c "import secrets; print(secrets.token_urlsafe(24))")
    echo "ARRAS_TOKEN=$token" > /etc/arras/token.env
fi
# shellcheck source=/dev/null
. /etc/arras/token.env

# public host name of the instance (IMDSv2), else its private address
imds=http://169.254.169.254/latest
host=localhost
if itoken=$(curl -sf -m 2 -X PUT "$imds/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 60"); then
    for key in public-hostname public-ipv4 local-ipv4; do
        if value=$(curl -sf -m 2 -H "X-aws-ec2-metadata-token: $itoken" "$imds/meta-data/$key") && [ -n "$value" ]; then
            host=$value
            break
        fi
    done
fi
echo "http://$host:$port/?token=$ARRAS_TOKEN" > /etc/arras/url

docker rm -f arras > /dev/null 2>&1 || true
exec docker run --rm --init --name arras --pull never \
    --env-file /etc/arras/token.env \
    -p "$port-$((port + 20)):$port-$((port + 20))" \
    -v /var/lib/arras/projects:/home/arras/arras-projects \
    "$ARRAS_IMAGE"

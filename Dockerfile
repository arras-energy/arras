# Arras Energy page server in a container (decision 16.31, #148)
#
#   docker build -t arras .
#   docker run --rm --user "$(id -u):$(id -g)" -p 127.0.0.1:8070-8090:8070-8090 \
#       -v ~/arras-projects:/home/arras/arras-projects arras
#
# `arras --docker` runs this image (ghcr.io/arras-energy/arras:latest, built by
# .github/workflows/docker.yaml) the same way, with a token made on the host;
# see arras.editor.container.

FROM python:3.12-slim

# module distributions to install (arras-NAME); other modules are installed when a
# model loads them (arras.model.install_module), which needs the network
ARG ARRAS_MODULES="pypower"
ARG ARRAS_MODULE_REPOSITORY="https://github.com/arras-energy/arras-{name}"

# git: the git+ requirements, and arras.model.install_module()
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

COPY . /tmp/arras
# the module distributions require arras from git, so this build's arras is
# installed again last, without its dependencies
RUN python -m pip install --no-cache-dir /tmp/arras \
    && for name in $ARRAS_MODULES; do \
        python -m pip install --no-cache-dir "arras-$name @ git+$(echo "$ARRAS_MODULE_REPOSITORY" | sed "s/{name}/$name/")" || exit 1; \
    done \
    && python -m pip install --no-cache-dir --no-deps --force-reinstall /tmp/arras \
    && rm -rf /tmp/arras

# arras --docker runs the container as the host user (any user and group ID), so
# the home folder is writable by every user, and site-packages too, so that
# install_module() can install modules in the container
RUN useradd --create-home --uid 1000 arras \
    && mkdir -p /home/arras/arras-projects \
    && chown arras:arras /home/arras/arras-projects \
    && chmod 1777 /home/arras \
    && chmod -R a+w /usr/local/lib/python3.12/site-packages /usr/local/bin

ENV HOME=/home/arras \
    ARRAS_PROJECTS=/home/arras/arras-projects \
    ARRAS_EDITOR_PORTS=8071-8090 \
    PYTHONUNBUFFERED=1
USER arras
WORKDIR /home/arras
VOLUME /home/arras/arras-projects
EXPOSE 8070 8071-8090

# every interface and any client address: only the ports that `docker run -p`
# publishes reach the server, and every request needs the session token
ENTRYPOINT ["arras"]
CMD ["--host", "0.0.0.0", "--remote", "--no-browser"]

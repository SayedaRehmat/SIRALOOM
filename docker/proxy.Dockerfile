# The web server of the installation: Caddy, built from its published source with the newest Go and libraries, because the ready-made
# image brings security updates only with its next version. It is the one program that the network can reach directly.
ARG CADDY_VERSION=2.11.9
FROM golang:1.27-alpine AS build
ARG CADDY_VERSION
WORKDIR /src
RUN printf 'package main\n\nimport (\n\tcaddycmd "github.com/caddyserver/caddy/v2/cmd"\n\t_ "github.com/caddyserver/caddy/v2/modules/standard"\n)\n\nfunc main() { caddycmd.Main() }\n' > main.go \
    && go mod init siraloom-proxy \
    && go get "github.com/caddyserver/caddy/v2@v${CADDY_VERSION}" golang.org/x/net@latest golang.org/x/crypto@latest github.com/klauspost/compress@latest \
    && go mod tidy \
    && CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o /caddy .

FROM caddy:2.11-alpine
# curl is not used by Caddy or SIRALOOM.
RUN apk del --no-cache curl && apk upgrade --no-cache
COPY --from=build /caddy /usr/bin/caddy
RUN setcap cap_net_bind_service=+ep /usr/bin/caddy && caddy version && caddy list-modules | grep -q '^http.handlers.reverse_proxy$'

FROM debian:bookworm-slim
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    openconnect vpnc-scripts iproute2 dante-server ca-certificates dnsutils procps curl python3 \
    && rm -rf /var/lib/apt/lists/* && useradd --no-create-home --shell /usr/sbin/nologin tunnel
COPY routes.sh sockd.conf /vpn/
ENTRYPOINT ["python3","/vpn/portal.py"]

FROM debian:bookworm-slim
ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-pip python3-venv nodejs npm bash curl wget git ca-certificates build-essential procps iproute2 iputils-ping unzip zip nano && rm -rf /var/lib/apt/lists/*
RUN ln -sf /usr/bin/python3 /usr/local/bin/python && ln -sf /usr/bin/pip3 /usr/local/bin/pip
WORKDIR /home/user
CMD ["sh","-lc","while :; do sleep 3600; done"]

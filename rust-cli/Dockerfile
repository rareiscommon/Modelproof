FROM rust:1.93-slim-bookworm AS builder
WORKDIR /app
COPY rust-cli/Cargo.toml rust-cli/Cargo.lock* ./
COPY rust-cli/src ./src
RUN cargo build --release

FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates && rm -rf /var/lib/apt/lists/* && useradd -m -u 10001 appuser
WORKDIR /app
COPY --from=builder /app/target/release/modelproof-cli /usr/local/bin/modelproof-cli
COPY prompts ./prompts
COPY data ./data
USER appuser
ENTRYPOINT ["modelproof-cli"]

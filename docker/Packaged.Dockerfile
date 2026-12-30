# Self-contained linux-x64 publish. Build context is artifacts/linux only.
ARG BASE=mcr.microsoft.com/dotnet/runtime-deps:11.0
FROM ${BASE}
WORKDIR /app
COPY . .
RUN chmod +x /app/Web && mkdir -p /data/images /data/keys && chown -R 1654:1654 /data
ENV ASPNETCORE_HTTP_PORTS=8080 Media__Root=/data/images KeysDirectory=/data/keys
USER 1654
EXPOSE 8080
ENTRYPOINT ["/app/Web"]

FROM mcr.microsoft.com/dotnet/sdk:11.0 AS build
WORKDIR /src
COPY global.json Directory.Build.props NuGet.Config ./
COPY Web/Web.csproj Web/
COPY Verdure.UI/Verdure.UI.csproj Verdure.UI/
RUN dotnet restore Web/Web.csproj
COPY Web/ Web/
COPY Verdure.UI/ Verdure.UI/
RUN dotnet publish Web/Web.csproj -c Release --no-restore -o /out -p:UseAppHost=false
FROM mcr.microsoft.com/dotnet/aspnet:11.0
WORKDIR /app
COPY --from=build /out/ ./
RUN mkdir -p /data/images /data/keys && chown -R app:app /data
ENV ASPNETCORE_HTTP_PORTS=8080 Media__Root=/data/images KeysDirectory=/data/keys
USER app
EXPOSE 8080
ENTRYPOINT ["dotnet","Web.dll"]

"""Build a source-only ZIP, including when this directory is outside a Git checkout."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parents[1]
top_level = (
    ".dockerignore", ".gitignore", "AGENTS.md", "README.md", "LICENSE", "compose.yaml",
    "compose.azure.yaml", "Directory.Build.props", "global.json", "MakerStation.slnx", "NuGet.Config",
    "docker/Dockerfile", "docker/Packaged.Dockerfile", "docker/realm.json",
    "docs/ReviewMail.env.example", "tests/compose.test.yaml",
    "deploy/package.ps1",
    "deploy/station/.helmignore", "deploy/station/Chart.yaml",
    "deploy/station/values.yaml", "deploy/station/templates/web.yaml",
    "deploy/keycloak/.helmignore", "deploy/keycloak/Chart.yaml",
    "deploy/keycloak/values.yaml", "deploy/keycloak/templates/server.yaml",
)
patterns = {
    "Web": {".cs", ".csproj", ".razor", ".css", ".js", ".sql", ".svg", ".webp"},
    "AppHost": {".cs", ".csproj"},
    "Verdure.UI": {".razor", ".css", ".cs", ".csproj"},
    "docker": {".ps1"},
    "docs": {".md"},
    "tests": {".py", ".mjs"},
    "tools": {".py"},
}
skip = {"bin", "obj", "data", "artifacts", "__pycache__", "node_modules"}


def sources():
    for name in top_level:
        yield root / name
    for folder, extensions in patterns.items():
        for path in (root / folder).rglob("*"):
            if any(p.startswith(".") or p in skip for p in path.relative_to(root).parts):
                continue
            if not path.is_file():
                continue
            if (path.suffix in extensions or path.name == "launchSettings.json"
                    or (path.parent == root / "Web/Locales" and path.suffix == ".json")):
                yield path


def main():
    files = sorted(sources())
    target = root / "artifacts/verdure-maker-station-source.zip"
    target.parent.mkdir(exist_ok=True)
    temp = target.with_suffix(".zip.tmp")
    with ZipFile(temp, "w", compression=ZIP_DEFLATED) as archive:
        for path in files:
            if path.resolve() != path:
                raise ValueError(f"Refusing linked source: {path}")
            archive.write(path, path.relative_to(root).as_posix())
    with ZipFile(temp) as archive:
        if archive.testzip() is not None:
            raise ValueError("Invalid source archive")
    temp.replace(target)
    print(f"{target.name}: {len(files)} files, {target.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()

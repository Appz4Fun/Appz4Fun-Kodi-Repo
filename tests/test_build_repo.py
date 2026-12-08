import os
import sys
from pathlib import Path
import xml.etree.ElementTree as ET

BUILD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build")
if BUILD_DIR not in sys.path:
    sys.path.insert(0, BUILD_DIR)

import build_repo
from kodirepo.addon_zip import read_addon
from conftest import make_addon_zip


def test_build_produces_both_channels(tmp_path):
    # One stable release (1.0.0) and one pre-release (1.1.0-beta).
    src = tmp_path / "src"
    src.mkdir()
    stable_zip = make_addon_zip(str(src), version="1.0.0")
    beta_zip = make_addon_zip(str(src), version="1.1.0-beta")

    releases = [
        {"tag_name": "v1.1.0-beta", "prerelease": True, "draft": False,
         "assets": [{"id": 2, "name": "plugin.video.sample-1.1.0-beta.zip",
                     "browser_download_url": "https://x/2"}]},
        {"tag_name": "v1.0.0", "prerelease": False, "draft": False,
         "assets": [{"id": 1, "name": "plugin.video.sample-1.0.0.zip",
                     "browser_download_url": "https://x/1"}]},
    ]
    asset_files = {1: stable_zip, 2: beta_zip}

    def fake_list_releases(repo, token=None):
        return releases

    def fake_download(asset, cache_dir, token=None):
        return asset_files[asset["id"]]

    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "icon.png").write_bytes(b"\x89PNGicon")
    (assets / "fanart.png").write_bytes(b"\x89PNGfan")
    out = tmp_path / "out"

    build_repo.build(
        sources={"base_url": "https://appz4fun.github.io/Appz4Fun-Kodi-Repo",
                 "repositories": ["Appz4Fun/sample"]},
        out_root=str(out),
        cache_dir=str(tmp_path / "cache"),
        assets_dir=str(assets),
        token=None,
        list_releases=fake_list_releases,
        download=fake_download,
    )

    # Stable: only 1.0.0; Beta: newest is 1.1.0-beta.
    stable_catalog = (out / "stable" / "addons.xml").read_text(encoding="utf-8")
    beta_catalog = (out / "beta" / "addons.xml").read_text(encoding="utf-8")
    assert 'version="1.0.0"' in stable_catalog
    assert "1.1.0-beta" not in stable_catalog
    assert "1.1.0-beta" in beta_catalog
    # Stable advertises its own repo addon; beta advertises the beta one.
    assert 'id="repository.appz4fun.stable"' in stable_catalog
    assert 'id="repository.appz4fun.beta"' in beta_catalog
    assert 'id="repository.appz4fun.stable" name="Appz4Fun Repository" version="1.0.1"' in stable_catalog
    assert 'id="repository.appz4fun.beta" name="Appz4Fun Repository (Beta)" version="1.0.1"' in beta_catalog
    # Landing page exists and links both channels.
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "Stable channel" in index and "Beta channel" in index
    # Beta retained both versions; stable retained only the stable one.
    assert (out / "beta" / "plugin.video.sample" / "plugin.video.sample-1.1.0-beta.zip").exists()
    assert (out / "stable" / "plugin.video.sample" / "plugin.video.sample-1.0.0.zip").exists()
    assert (out / "stable" / "repository.appz4fun.stable" / "repository.appz4fun.stable-1.0.1.zip").exists()
    assert (out / "beta" / "repository.appz4fun.beta" / "repository.appz4fun.beta-1.0.1.zip").exists()
    assert not (out / "stable" / "plugin.video.sample" / "plugin.video.sample-1.1.0-beta.zip").exists()
    # Landing links to each add-on's page, and the per-addon page lists all versions.
    assert 'href="stable/plugin.video.sample/"' in index
    beta_page = (out / "beta" / "plugin.video.sample" / "index.html").read_text(encoding="utf-8")
    assert 'href="plugin.video.sample-1.1.0-beta.zip"' in beta_page
    assert 'href="plugin.video.sample-1.0.0.zip"' in beta_page


def test_build_skips_unlistable_repo(tmp_path, capsys):
    # A source repo the token can't see (private, renamed, deleted) answers
    # 404. That repo is skipped with a WARN; the others still publish.
    import urllib.error

    src = tmp_path / "src"
    src.mkdir()
    ok_zip = make_addon_zip(str(src), version="1.0.0")

    releases = [
        {"tag_name": "v1.0.0", "prerelease": False, "draft": False,
         "assets": [{"id": 1, "name": "plugin.video.sample-1.0.0.zip",
                     "browser_download_url": "https://x/1"}]},
    ]

    def fake_list_releases(repo, token=None):
        if repo == "Appz4Fun/private-addon":
            raise urllib.error.HTTPError(
                f"https://api.github.com/repos/{repo}/releases",
                404, "Not Found", None, None)
        return releases

    def fake_download(asset, cache_dir, token=None):
        return ok_zip

    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "icon.png").write_bytes(b"\x89PNGicon")
    (assets / "fanart.png").write_bytes(b"\x89PNGfan")
    out = tmp_path / "out"

    build_repo.build(
        sources={"base_url": "https://appz4fun.github.io/Appz4Fun-Kodi-Repo",
                 "repositories": ["Appz4Fun/private-addon", "Appz4Fun/sample"]},
        out_root=str(out),
        cache_dir=str(tmp_path / "cache"),
        assets_dir=str(assets),
        token=None,
        list_releases=fake_list_releases,
        download=fake_download,
    )

    assert "WARN Appz4Fun/private-addon: cannot list releases" in capsys.readouterr().out
    stable_catalog = (out / "stable" / "addons.xml").read_text(encoding="utf-8")
    assert 'version="1.0.0"' in stable_catalog


def test_uploaded_zip_is_beta_only(tmp_path):
    packages = tmp_path / "beta-packages"
    packages.mkdir()
    archive = make_addon_zip(str(packages), addon_id="script.appz4fun.megappi", version="0.3.11")
    assets = tmp_path / "assets"
    assets.mkdir()
    out = tmp_path / "out"

    build_repo.build(
        sources={"base_url": "https://example.com", "repositories": []},
        out_root=str(out), cache_dir=str(tmp_path / "cache"),
        assets_dir=str(assets), token=None, beta_packages=packages,
    )

    stable = (out / "stable" / "addons.xml").read_text()
    beta = (out / "beta" / "addons.xml").read_text()
    assert "script.appz4fun.megappi" not in stable
    entry = ET.fromstring(beta).find("addon[@id='script.appz4fun.megappi']")
    assert entry is not None and entry.get("version") == "0.3.11"
    deployed = out / "beta" / "script.appz4fun.megappi" / os.path.basename(archive)
    assert deployed.read_bytes() == Path(archive).read_bytes()


SPEAKEASY = "service.xbmc4lyfe.speakeasy"


def _build_uploaded(tmp_path, stable=(), beta=()):
    """Build from uploaded packages only; return (out, stable xml, beta xml)."""
    dirs = {}
    for kind, items in (("stable", stable), ("beta", beta)):
        dirs[kind] = tmp_path / f"{kind}-packages"
        dirs[kind].mkdir()
        for addon_id, version in items:
            make_addon_zip(str(dirs[kind]), addon_id=addon_id, version=version)
    assets = tmp_path / "assets"
    assets.mkdir()
    out = tmp_path / "out"
    build_repo.build(
        sources={"base_url": "https://example.com", "repositories": []},
        out_root=str(out), cache_dir=str(tmp_path / "cache"),
        assets_dir=str(assets), token=None,
        beta_packages=dirs["beta"], stable_packages=dirs["stable"],
    )
    return (out, (out / "stable" / "addons.xml").read_text(),
            (out / "beta" / "addons.xml").read_text())


def test_uploaded_stable_zip_reaches_both_channels(tmp_path):
    out, stable, beta = _build_uploaded(tmp_path, stable=[(SPEAKEASY, "0.1.0")])

    for catalog in (stable, beta):
        entry = ET.fromstring(catalog).find(f"addon[@id='{SPEAKEASY}']")
        assert entry is not None and entry.get("version") == "0.1.0"
    for channel in ("stable", "beta"):
        assert (out / channel / SPEAKEASY / f"{SPEAKEASY}-0.1.0.zip").is_file()


def test_uploaded_prerelease_stays_out_of_stable(tmp_path):
    out, stable, beta = _build_uploaded(
        tmp_path, stable=[(SPEAKEASY, "0.1.0")], beta=[(SPEAKEASY, "0.2.0~beta.1")])

    assert ET.fromstring(stable).find(f"addon[@id='{SPEAKEASY}']").get("version") == "0.1.0"
    assert ET.fromstring(beta).find(f"addon[@id='{SPEAKEASY}']").get("version") == "0.2.0~beta.1"
    assert not (out / "stable" / SPEAKEASY / f"{SPEAKEASY}-0.2.0~beta.1.zip").exists()
    assert (out / "beta" / SPEAKEASY / f"{SPEAKEASY}-0.1.0.zip").is_file()


def test_missing_package_directories_are_fine(tmp_path):
    archive = make_addon_zip(str(tmp_path), addon_id="plugin.video.sample", version="1.0.0")
    assets = tmp_path / "assets"
    assets.mkdir()
    build_repo.build(
        sources={"base_url": "https://example.com", "repositories": ["Appz4Fun/sample"]},
        out_root=str(tmp_path / "out"), cache_dir=str(tmp_path / "cache"),
        assets_dir=str(assets), token=None,
        list_releases=lambda repo, token: [
            {"tag_name": "v1.0.0", "draft": False, "prerelease": False,
             "assets": [{"id": 1, "name": os.path.basename(archive)}]}],
        download=lambda asset, cache_dir, token: archive,
        beta_packages=tmp_path / "no-beta", stable_packages=tmp_path / "no-stable",
    )
    assert (tmp_path / "out" / "stable" / "addons.xml").is_file()


def _rejected(tmp_path, kind, addon_id, version, rename=None):
    directory = tmp_path / f"{kind}-packages"
    directory.mkdir(parents=True)
    archive = make_addon_zip(str(directory), addon_id=addon_id, version=version)
    if rename:
        os.rename(archive, directory / rename)
    try:
        build_repo._uploaded(directory, kind)
    except ValueError as exc:
        return str(exc)
    return None


def test_megappi_is_not_accepted_as_stable(tmp_path):
    assert "Invalid uploaded stable package" in _rejected(
        tmp_path, "stable", "script.appz4fun.megappi", "0.3.11")


def test_unlisted_addon_is_rejected(tmp_path):
    assert "Invalid uploaded beta package" in _rejected(
        tmp_path, "beta", "plugin.video.sample", "1.0.0")


def test_prerelease_version_is_rejected_in_stable(tmp_path):
    assert "Invalid uploaded stable package" in _rejected(
        tmp_path, "stable", SPEAKEASY, "0.2.0~beta.1")


def test_odd_version_shapes_are_rejected(tmp_path):
    for index, version in enumerate(("0.2", "0.2.0-beta.1", "0.2.0~nightly.1", "0.2.0~beta")):
        assert _rejected(tmp_path / f"case{index}", "beta", SPEAKEASY, version), version


def test_file_name_must_match_the_addon_inside(tmp_path):
    assert "Invalid uploaded stable package" in _rejected(
        tmp_path, "stable", SPEAKEASY, "0.1.0", rename=f"{SPEAKEASY}-0.1.1.zip")


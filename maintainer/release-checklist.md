# Release Checklist

Every v_ase release must keep the package, user documentation, agent contract,
and rendered examples in sync.

1. Update the version in `pyproject.toml`, `v_ase/_version.py`, the application
   shell, cache-busted JavaScript imports, and `CHANGELOG.md`.
2. Synchronize `CITATION.cff`, the documentation version, and any
   version-specific documentation with that exact release and artifact URL.
3. Update `README.md` and the versioned Read the Docs user guide for every
   user-visible behavior change. Keep the navigation, file-format tables,
   troubleshooting, examples, and public Python/CLI signatures current.
4. Update the canonical
   `v_ase/skills/visualizing-atomic-structures-with-v-ase/SKILL.md` and its
   one-level references for every semantic API, workflow, display, analysis,
   export, dependency, safety rule, or error-handling change.
5. Validate skill frontmatter, trigger/no-trigger cases, reference links,
   compact schema/capability indexes, every focused operation contract, all
   state profiles, and full capability parity. Verify default apply mutation
   paths and effective render cameras. If an AI failed because the skill or
   CLI contract was incomplete, update both and add a regression before release.
   Run `python scripts/check_skill_distribution.py` to verify actual npx
   discovery and complete project-scoped installation for Claude Code, Codex
   and Cursor. After GitHub publication, repeat with `--source lgyEthan/v_ase`.
   This check uses a disposable directory and leaves user clients unchanged.
6. Build the documentation with the pinned dependencies and treat every Sphinx
   warning as a release failure:

   ```bash
   python -m pip install -r docs/requirements.txt
   make -C docs html
   make -C docs linkcheck
   ```

   Open the generated home, quick start, one long workflow page, API/CLI
   reference, and troubleshooting in English and Korean at desktop and narrow
   widths. Switch the language on a page deep in the manual and open an old
   address such as `rdf-ko.html`. Confirm the feature-group sidebar, search, code blocks, tables,
   code-copy buttons, version label, and Edit-on-GitHub target. Exercise the
   home-page logo and its exact +Z, zero-roll initial camera. Confirm that all
   scientific examples—including isosurfaces, analysis plots, constraints,
   and trajectories—use their captured PNG/GIF rather than a live standalone
   scene; also verify that PDF/ePub use the same assets. Verify that
   every toctree entry and internal link resolves and that excluded
   `docs/design/` artifacts are not published.
7. In every release, because the pictures show the version beside the logo, run
   `python scripts/capture_readme_screenshots.py --expected-version X.Y.Z`
   with the candidate version and replace every README image and
   animation in both `docs/assets/` and `docs/assets/github/`, plus the logo
   payload at `docs/_interactive/scenes/logo.json`.
   Run `python scripts/build_docs_walkthrough_assets.py --steps-only` to
   regenerate the user guide's step images and frame manifest from those GIFs.
   Then run `capture_field_examples.py both`, `capture_hands_on.py`,
   `capture_tutorial_docs.py` and `capture_guide_examples.py` from `scripts/`.
   Check the version in each recording before publishing.
   Open the logo, constraint images, animation frames, and interactive logo
   to verify actual geometry, camera, lighting, clipping, and visibility.
8. Generate and check the typed feature reference with
   `python scripts/generate_ai_tool_reference.py --check`. Install the MCP
   extra and run native function, stdio, Streamable HTTP, legacy negotiation,
   progressive discovery, artifact-resource and schema parity tests. Run the complete browser AI workflows listed in the skill evaluation
   reference. Verify state, selection, edits, constraints, trajectory, camera
   directions, nonblank exact-size renders, exports, GUI-to-CLI collaboration
   events, multi-tab routing, and stale-revision rejection.
   For standalone HTML, reopen the GUI-downloaded file from `file://`, verify
   view-only navigation and playback at desktop/mobile sizes, extract its
   `.vase`, and assert that it makes no HTTP/HTTPS request. Also reopen it with
   JavaScript disabled and verify that the poster alone fills the exact export
   frame with no logo, header, border, or margin. Compare that poster to the
   first WebGL frame, trigger the cross-fade, and assert that frame bounds do
   not move. Exercise `%v_ase inline`, `%v_ase browser`, and `%v_ase auto` in a
   real notebook kernel.
   Run a fresh zero-context agent with only the canonical Skill and require it
   to use MCP/native tools and the HTTP JSON bridge rather than page-main-world evaluation. Require
   it to use compact `schema`, grouped focused operation schemas, and only the
   needed state profiles; inspect calculator state, exercise every operation
   and export, verify output contents, and run alone in its own document
   session. Record serialized response bytes, CLI calls, success, wall time,
   and provider-reported token fields so a regression cannot hide behind a
   successful final image.
9. Run the complete test suite, build wheel and source distribution, and run
   `twine check`. Inspect the sdist to confirm the Sphinx configuration,
   Markdown sources, selected documentation assets, and canonical Skill are
   present. The source README uses relative media paths. The Python package
   description uses public links to `main` for a local candidate. When
   preparing a public build, set the exact version's PyPI `repository-artifact`
   in `CITATION.cff` before building. The package description then links to
   that Git tag. Publish the matching source tag with its media before
   uploading the package to PyPI.
10. Push the release commit to GitHub and upload the same version to PyPI.
11. Pushing a new `v*` tag activates its manual through the Read the Docs
    rule **Activate release tags**. Confirm that `/en/vX.Y.Z/` opens. If it
    returns 404, sign in as the project owner and activate it under **Versions**.
    Wait for Read the Docs to finish the tag build. Verify the release version
    and `latest` resolve to the intended commits, the search index is current,
    and downloadable PDF/ePub artifacts build when enabled. Keep `stable`
    inactive until the project explicitly adopts a stable-channel policy.
12. Install the published wheel in a clean environment and verify
   `v_ase --version`, `v_ase gui`, canonical skill serving, and the documented
   end-to-end semantic workflow.
13. For desktop releases, dispatch `desktop.yml` at the release commit. Publish
    the exact wheel and source distribution produced by this workflow. Follow
    `desktop/README.md` for the local Developer ID signing and notarization
    procedure. Require all platform jobs to pass, including video encode/decode
    and corresponding-source checks. Sign
    both Mac architectures including their private runtimes, repeat packaged
    GUI tests on dedicated runners, require Apple **Accepted** for app and DMG,
    staple both, and
    verify every native component plus Gatekeeper. Publish checksums computed
    after stapling, public signing evidence, matching desktop source, and clear
    Mac/Windows installation instructions. Re-download and verify the actual
    public assets. Update the installer and ZIP links in `README.md`,
    `docs/desktop.md` and `docs/ko/desktop.md`
    when the corresponding binaries are available. For an offline
    HTML manual, pass `-D desktop_bundle_dir=/path/to/release` to Sphinx and
    write its HTML inside that release directory so that download links travel
    with the files. Keep Windows signing status separate. A sign-only refresh
    must not replace or retag the already tested Python distribution.

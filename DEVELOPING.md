# Publishing reviewed ATLAS updates

1. Implement and test changes in the private development repository. Preserve the finance regression baseline.
2. Review each changed file for confidentiality, data rights, financial definitions and source references.
3. Export only approved files into a clean public checkout. Use a reviewed file list and copy the files without Git metadata, history, local settings or caches.
4. Test the exported tree in a fresh environment. Reconcile the Kroger timing cases and verify browser controls and report downloads.
5. Commit on a public-repository branch, review the staged files and run offline GitHub Actions before merging. Review Actions output and verify signed-out access to the resulting public release.
6. If the hosted preview is active, verify the public URL in a signed-out browser after deployment. Check scenario isolation and report downloads.

Keep archived price data, market-derived results without redistribution clearance, and generated reports outside the public repository. The public repository grants no general right to reuse the source.

## Streamlit Community Cloud

Use the free service. Connect public GitHub repositories only and deploy `public_preview.py` from `main`. Select Python 3.13 and leave Secrets empty. Verify actual host startup, separate browser sessions and simultaneous report downloads before sharing the URL. Free hosts can sleep and have resource limits. [Official deployment instructions](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)

## Local SEC configuration

Run `install -d -m 700 "$HOME/.config/atlas"`, then `nano "$HOME/.config/atlas/settings.toml"`. Enter `sec_contact = "your real operator email"` using your own address, save with Control-O and Return, and exit with Control-X. Run `chmod 600 "$HOME/.config/atlas/settings.toml"`. Keep the file outside Git. For a local smoke test, use `python atlas_sec_credit_check.py`. This requests fresh Company Facts with the configured contact and labels the provenance of each response. Production hosting stays offline.

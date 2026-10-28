# Vendored `@adsk/weave-shadcn`

`adsk-weave-shadcn-1.2.0-alpha.3.tgz` is produced from `../weave-shadcn` (gitignored sibling) so CI and clean clones build without a separate checkout.

Regenerate:

```bash
cd ../weave-shadcn
npm install
npm run build
npm pack --pack-destination ../web/vendor
# rename pack output to adsk-weave-shadcn-1.2.0-alpha.3.tgz if needed
cd ../web && npm install
```

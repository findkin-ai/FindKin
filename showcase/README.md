# FindKin public showcase

FindKin is a private missing and found reporting project. This standalone showcase
contains the public-facing photo gallery interface, image compression, and the
helper used to rank scored results. It lets reviewers try selecting and clearing
a query image and a temporary gallery. Images stay in the browser.

Live face matching is disabled in this public showcase. The trained weights,
model runtime, private reports and photos, accounts, database, credentials,
authentication tools, deployment settings, and release scripts are excluded.

## Run locally

Install Node.js 20 or newer. From the frontend directory, run `npm ci`, then
`npm run dev`. Open the local URL displayed by Next.js.

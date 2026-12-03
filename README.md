# KRIO

KRIO is a predictive cold-chain monitoring system for seafood distributors. It collects temperature readings, shows device status, and alerts operators when temperatures are expected to cross a threshold. It also estimates the remaining shelf life of products.

- [Project site and report](https://zirambayam.github.io/KRIO/)
- [Next.js dashboard guide](apps/web/README.md) and [FastAPI guide](services/api/README.md)
- [API specification](docs/openapi.yaml) and [demo runbook](docs/demo/runbook.md)

## Run the demo locally

Set up the API using the [backend guide](services/api/README.md), then start the dashboard from the repository root:

```bash
cd apps/web
npm ci
NEXT_PUBLIC_API_BASE=http://127.0.0.1:8000 npm run dev
```

Open <http://localhost:3000>. Use the Simulation page to run emulator scenarios from the browser.

## Team

**Manut Team**

- Lead: Ramzi Alfito Rizky (24/540550/TK/60008)
- Member: Dien Muhammad Scientivan Kurniapramono (24/533571/TK/59114)
- Member: Yohanes Anthony Saputra (24/536237/TK/59524)

Department of Electrical and Information Engineering, Faculty of Engineering, Universitas Gadjah Mada.

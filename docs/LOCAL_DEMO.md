# Run the local demo

## Windows quick start

1. Install Node.js 20 or newer and 64-bit Python 3.11 or newer. Confirm both are available from a new terminal.
2. Download or clone the repository, then double-click [START_FINDKIN.bat](../START_FINDKIN.bat).
3. Open **Gallery demo** in the browser. Keep the launcher console open while using the app. Press Enter in that console to stop the server.

The first start downloads Python and frontend dependencies and builds the site. Later launches reuse the installed packages until their lock or requirement files change.

## Enable optional matching

Follow the [model setup guide](../models/README.md) and refresh the local gallery after placing a compatible, authorized encoder. Once the page shows that the local model is available, confirm you have permission to use the photos, select gallery images, and wait for gallery preparation. Pick a query image and select **Search gallery**. Clearing the gallery, refreshing, or closing the tab discards the photos and their cached embeddings.

## Manual startup

From the repository root, create and activate a virtual environment using your platform's normal procedure. Then run:

```text
python -m pip install -r backend/requirements-demo.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn backend.demo_api:app --host 127.0.0.1 --port 5178 --no-access-log
```

Open the localhost address printed by Uvicorn. For matching, the manual path also requires the YuNet detector in `models/` alongside the compatible encoder. Follow the [model guide](../models/README.md). Keep the API bound to loopback.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Launcher cannot find a command | Check that Node.js and Python are installed and on PATH. Reopen the terminal after installation. |
| The frontend build or dependency install fails | Read the first error in the console. Verify internet access and the stated Node.js and Python prerequisites. |
| Local model does not start | Check the encoder name, ONNX shape and permissions, and YuNet setup. Refresh after changing model files. |
| Some photos are skipped | Try an authorized image with one clearly visible face. |
| The local port is in use | Stop your earlier instance, or use a free loopback port with manual startup. |

# StockVault

Warehouse & Inventory Tracker desktop application.

---

## Quick Start

### Windows

Run the standalone executable directly:

```text
Windows/StockVault.exe
```

### macOS

Open the disk image and drag `StockVault.app` to Applications (or launch it directly):

```text
Mac/StockVault.dmg
```

> On first launch, macOS may show a security/permission popup — simply approve it to open the app.

### Linux (Python)

Follow the steps below to run StockVault from source.

---

## Running from Source (Linux / Python)

### Requirements

- Python 3.10 or higher

<br>

### 1. Open the Python Folder

Navigate to the `Python` directory inside the project:

```bash
cd Python
```

### 2. Create a Virtual Environment

Creates an isolated Python environment without modifying system packages:

```bash
python3 -m venv .venv
```

### 3. Activate the Virtual Environment

Activates the virtual environment for the current terminal session:

```bash
source .venv/bin/activate
```

### 4. Install Dependencies

Installs the required packages (`PyQt6`) listed in `requirements.txt`:

```bash
pip install -r requirements.txt
```

### 5. Run the Application

Launches the StockVault GUI:

```bash
python main.py
```

---

## Subsequent Runs

To launch the app again later, open the `Python` folder, activate the virtual environment, and run `main.py`:

```bash
cd Python
source .venv/bin/activate
python main.py
```

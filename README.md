<table>
  <tr>
    <td valign="middle">
      <img src="assets/logo.png" alt="StockVault Logo" width="200" />
    </td>
    <td valign="middle">
      <h1>StockVault</h1>
      <p>Warehouse &amp; Inventory Tracker — clean, lightweight desktop application.</p>
    </td>
  </tr>
</table>

StockVault helps you organize products by category, track stock levels and history, get low-stock alerts, and keep your data stored locally with SQLite—no cloud account required.

---

## Download (Recommended)

Ready-to-use installers and executables for **Windows**, **macOS**, and **Linux** are available on the [GitHub Releases](https://github.com/craftr-dev/StockVault/releases) page:

| Platform | Package | How to Run |
| --- | --- | --- |
| **Windows** | `.exe` | Download and run `StockVault.exe` directly. |
| **macOS** | `.dmg` | Open the `.dmg`, drag `StockVault.app` to **Applications**, and launch it. |
| **Linux** | `.AppImage` | Make executable (`chmod +x StockVault*.AppImage`) and run it. |

> **macOS note:** On first launch, macOS may ask for permission to open an app from an unidentified developer—approve it in **System Settings → Privacy & Security**.

---

## Run from Source (Python)

If you prefer to run StockVault directly with Python:

**Requirements:** Python 3.10 or higher

### 1. Clone the Repository

```bash
git clone https://github.com/craftr-dev/StockVault.git
cd StockVault
```

### 2. Create & Activate a Virtual Environment

**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Install Dependencies & Run

```bash
pip install -r requirements.txt
python main.py
```

---

## Next Launches (Source)

```bash
cd StockVault
source .venv/bin/activate   # On Windows: .venv\Scripts\Activate.ps1
python main.py
```

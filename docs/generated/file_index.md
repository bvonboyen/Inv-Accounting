# ⚠️ AUTO-GENERATED — DO NOT EDIT

## File index

### `src/__init__.py`

### `src/inv_accounting/__init__.py`

### `src/inv_accounting/__main__.py`
Internal imports:
- inv_accounting

### `src/inv_accounting/asset_pipeline/__init__.py`

### `src/inv_accounting/asset_pipeline/db_operations.py`
Purpose: See LICENSE file at the root of this repository for details on the MIT License.
External imports:
- datetime
- pandas
- sqlite3
- typing

### `src/inv_accounting/asset_pipeline/enricher.py`
Purpose: See LICENSE file at the root of this repository for details on the MIT License.
External imports:
- datetime
- pandas
- typing

### `src/inv_accounting/asset_pipeline/extractors.py`
Purpose: See LICENSE file at the root of this repository for details on the MIT License.
External imports:
- PyPDF2
- pdfplumber

### `src/inv_accounting/asset_pipeline/file_processing.py`
Purpose: See LICENSE file at the root of this repository for details on the MIT License.
External imports:
- datetime
- extractors
- os
- parsers
- sys
- typing

### `src/inv_accounting/asset_pipeline/ingestors.py`
Purpose: See LICENSE file at the root of this repository for details on the MIT License.
External imports:
- asset_pipeline
- datetime
- db_operations
- enricher
- file_processing
- os
- pandas
- typing

### `src/inv_accounting/asset_pipeline/parsers.py`
Purpose: See LICENSE file at the root of this repository for details on the MIT License.
External imports:
- dataclasses
- datetime
- dateutil
- pandas
- re
- sqlite3
- typing
- unicodedata

### `src/inv_accounting/cli.py`
Purpose: See LICENSE file at the root of this repository for details on the MIT License.
External imports:
- argparse
- sys
Internal imports:
- inv_accounting

### `src/inv_accounting/config.py`
Purpose: See LICENSE file at the root of this repository for details on the MIT License.
External imports:
- pathlib
- yaml

### `src/inv_accounting/tests/test_parsers.py`
External imports:
- pytest

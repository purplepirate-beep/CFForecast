# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

CFForecast is a tool for forecasting Cash Flow (CF) from General Ledger history. The project uses a Python/FastAPI backend and a Next.js frontend (based on .gitignore configuration). The project is in early development with no source code committed yet. 

## Stage 1 - Preparation

1. Build an interface for choosing the source data from the general ledger excel file. Interface should let users choose the source file and specific calendar quarters out of the ones available in the file.
2. After choosing the quarters the data should be grouped and presented in the balance sheet and income statement format showing with thin curvy arrows what grouped accounts went to what financial statement items. Group data as you see fit, according to typical accounting buckets. Go quarter by quarter to build a mapping table using the chosen quarters
3. Once completed identify the quarterly change patterns that will be used at the next stage for forecasting (examples are CAGR, % of revenue, % of costs, effective tax rate, etc)

## Stage 2 - Forecast

1. Create a separate interface showing the last analyzed quarter numbers in the form of a balance sheet and an income statement and the forecast of the same statements for the next quarter

## Development process

When instructed to build a feature:
1. Develop the feature - do not skip any step from the feature-dev 7 step process
2. Thoroughly test the feature with unit tests and integration tests and fix any issues

## Technical design

- The entire project should be packaged into a Docker container.  
- The backend should be in backend/ and be a uv project, using FastAPI.  
- The frontend should be in frontend/  
- The database should use SQLLite and be created from scratch each time the Docker container is brought up, allowing for a users table with sign up and sign in.  
- Consider statically building the frontend and serving it via FastAPI, if that will work.  
- There should be scripts in scripts/:  
```zsh
# Mac
scripts/start-mac.sh    # Start
scripts/stop-mac.sh     # Stop
```
Backend available at http://localhost:8000

## Color Scheme

- Accent Yellow: `#ecad0a`
- Blue Primary: `#209dd7`
- Purple Secondary: `#753991` (submit buttons)
- Dark Navy: `#032147` (headings)
- Gray Text: `#888888`
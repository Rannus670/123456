#!/usr/bin/env python3
"""
Toob äriregistri avaandmete API-st andmed klientide kohta.
Klientide registrikoodid loetakse clients.json failist.
Tulemused salvestatakse results.json faili.

API dokumentatsioon: https://avaandmed.ariregister.rik.ee/api

API võti:
  Sea keskkonnamuutuja ARIREGISTER_API_KEY või lisa .env faili:
    ARIREGISTER_API_KEY=sinu_api_võti

  API võtme saad: https://avaandmed.ariregister.rik.ee (registreeru ja loo võti)
"""

import json
import os
import sys
import time
from pathlib import Path

import requests

BASE_URL = "https://avaandmed.ariregister.rik.ee/api"
CLIENTS_FILE = Path("clients.json")
RESULTS_FILE = Path("results.json")
REQUEST_DELAY = 0.5  # sekundit päringute vahel


def load_env():
    """Laeb .env failist keskkonnamuutujad, kui fail on olemas."""
    env_file = Path(".env")
    if env_file.exists():
        with open(env_file) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, value = line.partition("=")
                    os.environ.setdefault(key.strip(), value.strip())


def get_company_details(registrikood: str, session: requests.Session) -> dict:
    """Toob ettevõtte põhiandmed registrikoodi järgi."""
    url = f"{BASE_URL}/ettevotted/{registrikood}"
    resp = session.get(url, timeout=15)
    resp.raise_for_status()
    return resp.json()


def get_annual_reports(registrikood: str, session: requests.Session) -> list:
    """Toob ettevõtte majandusaasta aruannete loetelu."""
    url = f"{BASE_URL}/ettevotted/{registrikood}/majandusaasta-aruanded"
    resp = session.get(url, timeout=15)
    if resp.status_code == 404:
        return []
    resp.raise_for_status()
    data = resp.json()
    # API tagastab kas listi või objekti koos listiga
    if isinstance(data, list):
        return data
    return data.get("content", data.get("aruanded", []))


def extract_basic_info(raw: dict) -> dict:
    """Eraldab põhiandmetest olulisemad väljad."""
    return {
        "registrikood": raw.get("registrikood"),
        "nimi": raw.get("nimi"),
        "staatus": raw.get("ettevotteStaatus", {}).get("kirjeldus") if isinstance(raw.get("ettevotteStaatus"), dict) else raw.get("ettevotteStaatus"),
        "aadress": raw.get("aadress"),
        "oiguslik_vorm": raw.get("oiguslikVorm", {}).get("kirjeldus") if isinstance(raw.get("oiguslikVorm"), dict) else raw.get("oiguslikVorm"),
        "registreerimise_kuupaev": raw.get("registreerimiseKuupaev"),
        "emtak_kood": raw.get("emtak", [{}])[0].get("kood") if raw.get("emtak") else None,
        "emtak_tegevusala": raw.get("emtak", [{}])[0].get("tegevusala") if raw.get("emtak") else None,
    }


def extract_report_summary(reports: list) -> list:
    """Eraldab aruannetest olulisemad väljad."""
    summaries = []
    for r in reports[:5]:  # kuni 5 viimast aruannet
        summaries.append({
            "aruande_aasta": r.get("aruandeAasta") or r.get("majandusaasta"),
            "esitamise_kuupaev": r.get("esitamiseKuupaev"),
            "staatus": r.get("staatus", {}).get("kirjeldus") if isinstance(r.get("staatus"), dict) else r.get("staatus"),
            "kaive": r.get("kaive") or r.get("myygitulu"),
            "puhaskasum": r.get("puhaskasum"),
            "varad_kokku": r.get("varadKokku"),
        })
    return summaries


def load_clients() -> list:
    if not CLIENTS_FILE.exists():
        print(f"Viga: fail '{CLIENTS_FILE}' ei leitud.", file=sys.stderr)
        sys.exit(1)
    with open(CLIENTS_FILE, encoding="utf-8") as f:
        return json.load(f)


def main():
    load_env()

    api_key = os.environ.get("ARIREGISTER_API_KEY", "").strip()
    if not api_key:
        print(
            "Viga: API võti puudub.\n"
            "Sea ARIREGISTER_API_KEY keskkonnamuutuja või lisa .env faili:\n"
            "  ARIREGISTER_API_KEY=sinu_api_võti\n"
            "\nAPI võtme saad: https://avaandmed.ariregister.rik.ee",
            file=sys.stderr,
        )
        sys.exit(1)

    clients = load_clients()
    print(f"Laen andmeid {len(clients)} kliendi kohta...\n")

    session = requests.Session()
    session.headers.update({
        "Accept": "application/json",
        "Authorization": f"Bearer {api_key}",
    })

    results = []

    for client in clients:
        registrikood = str(client.get("registrikood", "")).strip()
        label = client.get("nimi", registrikood)

        if not registrikood:
            print(f"  [!] Vahelan kirjet ilma registrikoodita: {client}")
            continue

        print(f"  Pärin: {label} ({registrikood})")

        entry = {"registrikood": registrikood, "sisendnimi": label}

        try:
            raw = get_company_details(registrikood, session)
            entry["pohiandmed"] = extract_basic_info(raw)
        except requests.HTTPError as e:
            entry["pohiandmed"] = {"viga": str(e)}
            print(f"    -> põhiandmete viga: {e}")

        time.sleep(REQUEST_DELAY)

        try:
            reports = get_annual_reports(registrikood, session)
            entry["majandusaasta_aruanded"] = extract_report_summary(reports)
            print(f"    -> leitud {len(reports)} aruannet")
        except requests.HTTPError as e:
            entry["majandusaasta_aruanded"] = {"viga": str(e)}
            print(f"    -> aruannete viga: {e}")

        results.append(entry)
        time.sleep(REQUEST_DELAY)

    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"\nValmis! Tulemused salvestatud: {RESULTS_FILE}")


if __name__ == "__main__":
    main()

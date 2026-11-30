# Planification et exploitation (Volet ASI)

## 1. Exécution quotidienne sous Linux (`cron`)

Ouvrir la crontab (`crontab -e`) et ajouter :

```cron
# Collecte quotidienne Vigie Wouri à 06h00 (avec sauvegarde + rapport)
0 6 * * * cd /srv/vigie_wouri && /srv/vigie_wouri/.venv/bin/python main.py >> /srv/vigie_wouri/logs/cron.log 2>&1

# Purge hebdomadaire (dimanche à 03h00 : captures > 30 jours et annonces retirées)
0 3 * * 0 cd /srv/vigie_wouri && /srv/vigie_wouri/.venv/bin/python -m src.exploitation.asi --purge >> /srv/vigie_wouri/logs/cron.log 2>&1
```

## 2. Exécution quotidienne sous Linux (`systemd` service + timer)

`/etc/systemd/system/vigie-wouri.service` :

```ini
[Unit]
Description=Vigie Wouri Marketplace - Collecte quotidienne
After=network.target

[Service]
Type=oneshot
WorkingDirectory=/srv/vigie_wouri
ExecStart=/srv/vigie_wouri/.venv/bin/python main.py --purge
```

`/etc/systemd/system/vigie-wouri.timer` :

```ini
[Unit]
Description=Planification quotidienne de Vigie Wouri Marketplace

[Timer]
OnCalendar=*-*-* 06:00:00
Persistent=true

[Install]
WantedBy=timers.target
```

Activation : `sudo systemctl enable --now vigie-wouri.timer`

## 3. Exécution quotidienne sous Windows (Planificateur de tâches)

```powershell
schtasks /Create /SC DAILY /TN "VigieWouri_Quotidien" /ST 06:00 /TR "c:\Users\HP\Documents\scrapping\.venv\Scripts\python.exe c:\Users\HP\Documents\scrapping\vigie_wouri\main.py --purge" /F
```

## 4. Rotation des journaux, sauvegarde et alertes
- **Rotation des logs** : configurée dans `src/exploitation/asi.py` via `RotatingFileHandler` (`logs/vigie.log`, 5 Mo max, 5 archives).
- **Sauvegarde quotidienne SQLite** : exécutée à chaque passage via `sqlite3.backup()` dans `sauvegardes/vigie_AAAA-MM-JJ.db`.
- **Alerte en cas d'échec** : log `CRITICAL` + création de `logs/alerte_echec_AAAA-MM-JJ.json` si une étape échoue.
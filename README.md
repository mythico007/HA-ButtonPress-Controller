# Button Press Controller

Experimentelle Home-Assistant-Custom-Integration für bereits eingebundene Taster und Schalter. Sie verarbeitet `event`-Entitäten oder frei zugeordnete Home-Assistant-Trigger – unabhängig davon, ob die Quelle beispielsweise Matter, Zigbee, Z-Wave oder Homematic verwendet. Voraussetzung ist, dass die jeweilige Integration in Home Assistant passende Ereignisse, Zustände oder Gerätetrigger bereitstellt. Die Integration koppelt keine Geräte und führt keine Aktionen direkt aus.

## Installation und Einrichtung

Voraussetzung ist Home Assistant 2025.5 oder neuer mit einer bereits eingerichteten Ereignisquelle. Matter ist nicht erforderlich. Diese Version ist die API-Zielversion, **noch nicht auf einer echten Home-Assistant-Installation validiert**.

Den Ordner `custom_components\button_press_controller` nach `config\custom_components\button_press_controller` kopieren und Home Assistant neu starten. Alternativ nach Veröffentlichung `https://github.com/mythico007/HA-ButtonPress-Controller` in HACS als benutzerdefiniertes Repository der Kategorie **Integration** hinzufügen und installieren. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** „Button Press Controller“ und ein vorhandenes Gerät auswählen. Pro registriertem Gerät ist ein Integrationseintrag möglich. Für Trigger ohne zugehöriges registriertes Gerät die Geräteauswahl leer lassen und stattdessen einen Namen eingeben.

Anschließend die Ereignisquelle auswählen:

- **Ereignisentitäten:** Vorhandene `event`-Entitäten des Geräts bestätigen. Die automatische Zuordnung versteht `multi_press_1/2/3`, `single_press`, `double_press`, `triple_press`, `long_press` und `long_release` sowie die HA-Ereignisse `long_press_start`, `long_press_end` und `multi_press` mit `press_count` 2 oder 3. Andere Ereignistypen erfordern die Trigger-Zuordnung.
- **Home-Assistant-Trigger:** Bis zu 32 Tasten anlegen und für jede Taste mindestens einen Trigger über den üblichen Trigger-Editor einem Ereignis zuordnen. Mehrere Trigger pro Ereignis sind möglich. So können beispielsweise Zigbee- oder Z-Wave-Gerätetrigger, Homematic-Ereignisse und Zustandswechsel einer `binary_sensor`-Entität verwendet werden, soweit die jeweilige Geräteintegration sie anbietet. Ein/Aus-Zustände werden nicht automatisch interpretiert; die gewünschte Zuordnung ist ausdrücklich zu konfigurieren.

Für einen Long-Press getrennte Trigger für Beginn und Ende zuordnen, sofern das Gerät beide meldet. Bei fehlendem Ende stoppt der Sicherheits-Timeout die Wiederholungen; ein fehlendes Release wird nicht erfunden. Trigger und Tastennamen lassen sich später in den Optionen ändern. Um die Zahl der Tasten zu ändern, den Eintrag nach Sicherung der Einstellungen neu anlegen. Bereits eingerichtete Matter-Einträge bleiben nutzbar.

Unter **Konfigurieren** den geräteweiten Sicherheits-Timeout und jeweils eine Taste auswählen und deren Wiederholungsmodus, Intervall und maximale Anzahl einstellen. Für weitere Tasten den Dialog erneut öffnen. Die Auswahl der Tastenentitäten lässt sich durch Entfernen und erneutes Hinzufügen der Integration ändern. Für Ereignisentitäten gibt es keine feste Tastenzahl; im Trigger-Modus sind es bis zu 32 Tasten pro Eintrag.

### Umstieg vom bisherigen Namen

Die frühere Domain `matter_button_controller` wird nicht automatisch migriert. Falls die frühere Version bereits eingerichtet wurde, zunächst ihre Geräte- und Tasteneinstellungen notieren, die alte Integration entfernen und den neuen Button Press Controller erneut einrichten. Anschließend den alten Integrationsordner entfernen und Home Assistant neu starten.

Bestehende Automationen müssen ihren Ereignistyp von `matter_button_controller_event` auf `button_press_controller_event` ändern. Für bestehende Dashboards die alte Ressource durch `/button_press_controller/button-press-controller-card.js` ersetzen und den Kartentyp von `custom:matter-button-controller-card` auf `custom:button-press-controller-card` ändern.

## Lovelace-Karte

Die Integration enthält eine responsive Live-Übersicht mit Verbindungsstatus, unabhängigen Tastenzuständen, letztem Ereignis und Wiederholungszähler. Die Karte ist eine Anzeige: Bei Event-Entitäten öffnet ein Klick deren Details und löst keinen Tastendruck aus. Bei Trigger-Tasten existiert nicht zwingend eine zugehörige Entität; diese Kacheln sind nicht anklickbar. Trigger-Tasten werden aus Datenschutzgründen nur Administratoren angezeigt.

Bei über die Oberfläche verwalteten Lovelace-Ressourcen registriert die Integration die Karte automatisch. Nach der Einrichtung den Browser neu laden und im Dashboard-Editor **Button Press Controller** hinzufügen. Bei mehreren Geräten im Karteneditor das gewünschte Gerät auswählen; bei genau einem Gerät ist die Auswahl automatisch.

Bereits vorhandene Ressourceneinträge bleiben unverändert. Ist ein vorhandener Eintrag für `/button_press_controller/button-press-controller-card.js` nicht vom Typ **JavaScript-Modul**, muss sein Typ manuell korrigiert werden. Bei YAML-verwalteten Lovelace-Ressourcen erfolgt keine automatische Änderung; dort die Ressource in der eigenen Konfiguration ergänzen:

```yaml
lovelace:
  mode: yaml
  resources:
    - url: /button_press_controller/button-press-controller-card.js
      type: module
```

Zur Deinstallation zuerst alle Button-Press-Controller-Einträge unter **Geräte & Dienste** entfernen und erst danach die Integrationsdateien beziehungsweise das HACS-Paket löschen. Beim Entfernen des letzten Eintrags wird die automatisch angelegte Ressource gelöscht; manuell vorhandene oder nachträglich anders konfigurierte Ressourcen bleiben bestehen. Im YAML-Modus ist der Ressourceneintrag selbst zu entfernen. Werden die Integrationsdateien zuerst entfernt und Home Assistant neu gestartet, kann die Integration ihre Ressource nicht mehr selbst aufräumen.

Die Ressource wird von der Integration bereitgestellt; es muss keine zusätzliche Datei in `www` kopiert werden. HACS verwaltet hier die **Integration**, nicht zusätzlich ein eigenständiges Dashboard-Repository. Alternativ zur visuellen Konfiguration:

```yaml
type: custom:button-press-controller-card
title: Wohnzimmer
device_id: GERAETE_REGISTER_ID
```

`title` und `device_id` sind optional; die Geräte-ID muss angegeben werden, wenn mehrere Controller eingerichtet sind. Die Karte nutzt eine authentifizierte Home-Assistant-WebSocket-Verbindung. Nach einem Reload zeigt sie den aktuellen Zustand aus der Integration; sie speichert keine Historie.

### Licht mit dem Assistenten einrichten

Nach der Einrichtung mindestens einer Ereignisquelle zeigt die Karte Administratoren **Licht einrichten**. Im Dialog die gewünschte Taste betätigen oder auswählen, ein Licht, eine Aktion und eine Geste auswählen und die Automation bestätigen. Verfügbar sind Umschalten, Ein-/Ausschalten und schrittweises Hell-/Dunkeldimmen. Beim Dimmen ist langes Drücken vorausgewählt: Der erste Dimmschritt erfolgt beim Beginn, weitere folgen entsprechend den Wiederholungseinstellungen der Taste. Das Licht muss dimmbar sein.

Der Assistent erkennt nur bereits in der Integration eingerichtete Tasten. Die gewählte Geste muss die Ereignisquelle tatsächlich liefern; im Trigger-Modus muss sie zuvor zugeordnet worden sein. Das Betätigen einer Taste zum Erkennen kann bereits vorhandene Automationen auslösen. Ohne gemeldetes Loslassen laufen Wiederholungen bis zum eingestellten Limit beziehungsweise Sicherheits-Timeout weiter.

Home Assistant speichert nach Bestätigung eine eigene, unter **Einstellungen → Automationen & Szenen** bearbeitbare Automation; sie bleibt beim Entfernen der Integration bestehen und muss bei Bedarf dort manuell gelöscht werden. Die reguläre Home-Assistant-Schnittstelle kann dabei die Automationsdatei neu formatieren und vorhandenen Einträgen ohne ID eine ID hinzufügen. Voraussetzung sind Administratorrechte und die über die Oberfläche verwaltete Automationskonfiguration (normalerweise `automation: !include automations.yaml`). Nach dem Speichern zeigt der Dialog an, ob die Aktivierung bereits bestätigt ist. Wird sie nicht bestätigt, die Automation und Einbindung von `automations.yaml` in Home Assistant prüfen. Bei einem Verbindungsfehler vor einem erneuten Versuch zuerst kontrollieren, ob die Automation schon gespeichert wurde, um Duplikate zu vermeiden. Werden Tasten oder virtuelle Geräte neu eingerichtet, müssen deren IDs in bestehenden Automationen gegebenenfalls angepasst werden.

## Ereignisse und Automation

Der Event-Bus-Typ lautet `button_press_controller_event`. Die Daten enthalten `device_id` (Home-Assistant-Geräteregister-ID oder bei Quellen ohne Gerät eine erzeugte `virtual_…`-ID), `button_id` (Quell-Entitäts-ID oder bei Trigger-Zuordnung `button_1`, `button_2` usw.), `event_type`, `timestamp` (UTC), `sequence_number` (pro Integrationseintrag, beginnt nach jedem Laden erneut bei 1) und `repeat_count`. Bei Trigger-Tasten ist die Kombination aus `device_id` und `button_id` eindeutig. Die virtuelle Geräte-ID steht in der Integrationsdiagnose und ändert sich, wenn der Eintrag neu angelegt wird. Mögliche Ereignisse: `single_press`, `double_press`, `triple_press`, `long_press_start`, `long_press_repeat`, `long_press_end`.

Beispiel für eine reguläre Automation; IDs und Aktion ersetzen:

```yaml
alias: Licht mit Matter-Taster
triggers:
  - trigger: event
    event_type: button_press_controller_event
    event_data:
      device_id: "GERAETE_REGISTER_ID"
      button_id: event.wohnzimmer_taste_1
      event_type: single_press
actions:
  - action: light.toggle
    target:
      entity_id: light.wohnzimmer
```

In der Automationsoberfläche kann stattdessen ein Ereignis-Auslöser mit diesem Event-Typ und entsprechenden Ereignisdaten gewählt werden. Zum Umstieg die Aktionen des ursprünglichen Blueprints in solche Automationen übernehmen: `multi_press_1/2/3` entsprechen `single/double/triple_press`, die initiale, wiederholte und Release-Aktion entsprechen `long_press_start/repeat/end`. Während der Migration den alten Blueprint für dieselben Aktionen deaktivieren, um Doppelausführungen zu vermeiden.

## Verhalten und Grenzen

- Jede Taste arbeitet unabhängig. Die erste Wiederholung erfolgt nach dem eingestellten Intervall. Bei `fixed` und `until_release_limited` endet die Wiederholung zusätzlich bei der Maximalzahl; `until_release` ignoriert diese Grenze. Alle Modi sind durch den geräteweiten Timeout begrenzt. Ein tatsächliches Release während eines noch aktiven Holds sendet `long_press_end`; Timeout und Verbindungsverlust erzeugen **kein** künstliches Release.
- **Ereignisentitäten:** Unterbrechungen einer ausgewählten Entität beenden alle aktiven Holds des Geräts. Beim Start und beim Übergang von `unknown`/`unavailable` wird der vorhandene Zustand nur als Ausgangswert übernommen. Bei einer noch nie ausgelösten Entität kann deshalb das erste Ereignis nach `unknown` verworfen werden: Ein echtes Ereignis und eine Wiederherstellung sind dort nicht zuverlässig zu unterscheiden. Identische oder ältere Event-Zeitstempel sowie reine Attributänderungen werden ignoriert. Nach Neustart oder Reload dient der aktuelle Entitätszustand als Ausgangswert; ohne verfügbare Zeitstempelhistorie können verspätete ältere Ereignisse danach nicht in jedem Fall erkannt werden.
- **Trigger:** Die Integration erkennt bei beliebigen Gerätetriggern keinen zuverlässigen Verbindungsstatus; die Karte zeigt daher „Verbindung unbekannt“. Ein Verbindungsverlust beendet laufende Holds nicht unmittelbar, sondern spätestens beim Sicherheits-Timeout. Zustandsauslöser aus oder nach `unknown`/`unavailable` sowie reine Attributänderungen ohne explizit gewähltes Attribut werden ignoriert. Sonstige Trigger werden entsprechend ihrer HA-Konfiguration verarbeitet; eine protokollübergreifende Duplikaterkennung oder Wiederherstellung verlorener Ereignisse ist nicht möglich.
- Die Ereignisnummer ist nicht persistent. Die Integration überwacht keine physische Tastenstellung und kann fehlende Geräteereignisse nicht rekonstruieren.
- Diagnose über **Geräte & Dienste → Button Press Controller → Diagnose herunterladen**: Zustände, letzte Ereignisse, Wiederholungszähler, Abbruchgründe und Verfügbarkeit. Die Diagnose enthält Geräte- und Entitäts-IDs.

## Tests

`python -m unittest discover -s tests -v` prüft die zustandsbehaftete Kernlogik und die Home-Assistant-Adapter mit Testdoubles; `node --test tests\test_card.cjs` prüft die Karte. Tests in einer echten Home-Assistant-Umgebung und mit den gewünschten Geräten sind vor produktivem Einsatz erforderlich.

## Veröffentlichung vorbereiten

Die Repositorystruktur, `hacs.json`, Brand-Icon und lokale GitHub-Actions-Datei sind vorbereitet. Vor einer tatsächlichen Veröffentlichung müssen Repository und Repository-Beschreibung auf GitHub angelegt und die HACS-/Hassfest-Prüfungen auf GitHub sowie Tests mit Home Assistant durchgeführt werden. Es wurde nichts veröffentlicht.

## Lizenz

Copyright 2026 Mythico007. Dieses Projekt steht unter der [Apache-Lizenz 2.0](LICENSE). Der ursprüngliche Blueprint und sein separater MIT-Lizenzhinweis stehen in `THIRD_PARTY_NOTICES.md`.

"""One place for the bilingual label format used for tabs and headings: "English · עברית"."""

SEP = " · "


def bi(en: str, he: str) -> str:
    return f"{en}{SEP}{he}"


# (English, Hebrew) names of the module tabs. The tab button uses bi(*name); the heading at the
# top of the tab uses the same pair (ui_kit.title), so the two always match.
NAME_PHOTO_HAZARDS = ("Photo hazards", "זיהוי מפגעים בתמונה")
NAME_INCIDENT_INTAKE = ("Incident intake", "דיווח על אירוע")
NAME_COMPLIANCE = ("Checks and training due", "מועדי בדיקות והדרכות")
NAME_CORRECTIVE = ("Corrective actions", "פעולות מתקנות")
NAME_TOOLBOX = ("Toolbox talk", "שיחת בטיחות")

# report types (common/schemas.ReportType)
REPORT_TYPES = {"accident": bi("Accident", "תאונה"), "near_miss": bi("Near miss", "כמעט תאונה"),
                "hazard": bi("Hazard", "מפגע")}

# page and module tab names, shared by app/registry.py and the modules' ui.py files
EMPLOYEES = bi("For employees", "לעובדים")
MANAGERS = bi("For managers", "למנהלים")
PHOTO_HAZARDS = bi(*NAME_PHOTO_HAZARDS)
INCIDENT_INTAKE = bi(*NAME_INCIDENT_INTAKE)
COMPLIANCE = bi(*NAME_COMPLIANCE)
CORRECTIVE = bi(*NAME_CORRECTIVE)
TOOLBOX = bi(*NAME_TOOLBOX)

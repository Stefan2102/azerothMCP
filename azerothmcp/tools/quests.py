#!/usr/bin/env python3
"""Quest tools"""

import json

from ..db import execute_query


QUEST_GIVERS = """
    SELECT 'creature' AS type, s.id AS entry, t.name, NULL AS event
      FROM creature_queststarter s LEFT JOIN creature_template t ON t.entry = s.id WHERE s.quest = %(quest)s
    UNION ALL
    SELECT 'gameobject', s.id, t.name, NULL
      FROM gameobject_queststarter s LEFT JOIN gameobject_template t ON t.entry = s.id WHERE s.quest = %(quest)s
    UNION ALL
    SELECT 'item', t.entry, t.name, NULL FROM item_template t WHERE t.startquest = %(quest)s
    UNION ALL
    SELECT 'creature', s.id, t.name, s.eventEntry
      FROM game_event_creature_quest s LEFT JOIN creature_template t ON t.entry = s.id WHERE s.quest = %(quest)s
    UNION ALL
    SELECT 'gameobject', s.id, t.name, s.eventEntry
      FROM game_event_gameobject_quest s LEFT JOIN gameobject_template t ON t.entry = s.id WHERE s.quest = %(quest)s
"""

QUEST_ENDERS = """
    SELECT 'creature' AS type, s.id AS entry, t.name
      FROM creature_questender s LEFT JOIN creature_template t ON t.entry = s.id WHERE s.quest = %(quest)s
    UNION ALL
    SELECT 'gameobject', s.id, t.name
      FROM gameobject_questender s LEFT JOIN gameobject_template t ON t.entry = s.id WHERE s.quest = %(quest)s
"""

QUEST_AVAILABLE = 19  # condition source type


def _filled(row: dict) -> dict:
    return {k: v for k, v in row.items() if v}


def _missing(table: str, key: str, ids: list[int]) -> list[int]:
    """The IDs that have no row in the table."""
    if not ids:
        return []
    rows = execute_query(f"SELECT {key} AS id FROM {table} WHERE {key} IN ({', '.join(['%s'] * len(ids))})", "world", tuple(ids))
    return sorted(set(ids) - {row["id"] for row in rows})


def register_quest_tools(mcp):
    """Register quest-related tools."""

    @mcp.tool()
    def get_quest_template(entry: int, full: bool = False) -> str:
        """Get quest_template data (compacted by default, use full=True for all fields)."""
        try:
            results = execute_query(
                "SELECT * FROM quest_template WHERE ID = %s",
                "world",
                (entry,)
            )
            if not results:
                return json.dumps({"error": f"No quest found with ID {entry}"})

            quest = results[0]

            if full:
                return json.dumps(quest, default=str)

            # Return essential fields only
            compact = {
                "ID": quest["ID"],
                "LogTitle": quest.get("LogTitle"),
                "LogDescription": quest.get("LogDescription"),
                "QuestLevel": quest.get("QuestLevel"),
                "MinLevel": quest.get("MinLevel"),
                "QuestType": quest.get("QuestType"),
            }

            # Add optional fields only if non-zero/non-empty
            if quest.get("AllowableRaces"):
                compact["AllowableRaces"] = quest["AllowableRaces"]
            if quest.get("RewardMoney"):
                compact["RewardMoney"] = quest["RewardMoney"]
            if quest.get("RewardXPDifficulty"):
                compact["RewardXPDifficulty"] = quest["RewardXPDifficulty"]

            # Fetch quest_template_addon for PrevQuestID, NextQuestID, AllowableClasses
            addon = execute_query(
                "SELECT PrevQuestID, NextQuestID, AllowableClasses FROM quest_template_addon WHERE ID = %s",
                "world",
                (entry,)
            )
            if addon:
                addon_data = addon[0]
                if addon_data.get("AllowableClasses"):
                    compact["AllowableClasses"] = addon_data["AllowableClasses"]
                if addon_data.get("PrevQuestID"):
                    compact["PrevQuestID"] = addon_data["PrevQuestID"]
                if addon_data.get("NextQuestID"):
                    compact["NextQuestID"] = addon_data["NextQuestID"]

            # Add objectives if present
            objectives = []
            for i in range(1, 5):
                if quest.get(f"RequiredNpcOrGo{i}"):
                    objectives.append({
                        "type": "npc_or_go",
                        "id": quest[f"RequiredNpcOrGo{i}"],
                        "count": quest.get(f"RequiredNpcOrGoCount{i}", 0)
                    })
            for i in range(1, 7):
                if quest.get(f"RequiredItemId{i}"):
                    objectives.append({
                        "type": "item",
                        "id": quest[f"RequiredItemId{i}"],
                        "count": quest.get(f"RequiredItemCount{i}", 0)
                    })
            if objectives:
                compact["objectives"] = objectives

            compact["_hint"] = "Use full=True for all fields"
            return json.dumps(compact, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def search_quests(name_pattern: str, limit: int = 20) -> str:
        """Search quests by name or ID pattern."""
        try:
            if name_pattern.isdigit():
                results = execute_query(
                    "SELECT ID, QuestLevel, MinLevel, LogTitle FROM quest_template WHERE ID = %s",
                    "world",
                    (int(name_pattern),)
                )
            else:
                results = execute_query(
                    f"SELECT ID, QuestLevel, MinLevel, LogTitle FROM quest_template WHERE LogTitle LIKE %s LIMIT {min(limit, 100)}",
                    "world",
                    (f"%{name_pattern}%",)
                )
            return json.dumps(results, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def diagnose_quest(quest_id: int) -> str:
        """Comprehensive quest diagnostics with fix hints."""
        try:
            quest = execute_query(
                "SELECT * FROM quest_template WHERE ID = %s",
                "world",
                (quest_id,)
            )
            
            if not quest:
                return json.dumps({"error": f"Quest {quest_id} not found"})
            
            quest_data = quest[0]
            issues = []

            def issue(severity, text, fix_hint):
                issues.append({"severity": severity, "issue": text, "fix_hint": fix_hint})

            givers = execute_query(QUEST_GIVERS, "world", {"quest": quest_id})
            enders = execute_query(QUEST_ENDERS, "world", {"quest": quest_id})
            if not givers:
                issue("WARNING", "No quest givers found",
                      "Add entries to creature_queststarter or gameobject_queststarter, unless a script or spell gives the quest")
            if not enders:
                issue("WARNING", "No quest enders found", "Add entries to creature_questender or gameobject_questender")
            for row in givers + enders:
                if row["name"] is None:
                    issue("ERROR", f"{row['type']} {row['entry']} has no template", "Add the template or remove the quest relation")

            addon = execute_query("SELECT * FROM quest_template_addon WHERE ID = %s", "world", (quest_id,))
            addon = _filled(addon[0]) if addon else {}
            addon.pop("ID", None)
            followers = execute_query(
                "SELECT a.ID, q.LogTitle FROM quest_template_addon a JOIN quest_template q ON q.ID = a.ID WHERE ABS(a.PrevQuestID) = %s",
                "world", (quest_id,)
            )

            # A negative PrevQuestID means that the other quest has to be active instead of rewarded
            chain = {k: abs(addon[k]) for k in ("PrevQuestID", "NextQuestID", "BreadcrumbForQuestId") if k in addon}
            for missing in _missing("quest_template", "ID", list(chain.values())):
                fields = ", ".join(k for k, v in chain.items() if v == missing)
                issue("ERROR", f"{fields} points to quest {missing}, which does not exist", "Correct quest_template_addon")

            targets = [quest_data[f"RequiredNpcOrGo{i}"] for i in range(1, 5)]
            items = [quest_data[f"RequiredItemId{i}"] for i in range(1, 7)]
            for table, ids in (
                ("creature_template", [t for t in targets if t > 0]),
                ("gameobject_template", [-t for t in targets if t < 0]),
                ("item_template", [i for i in items if i]),
            ):
                for missing in _missing(table, "entry", ids):
                    issue("ERROR", f"Objective {missing} is missing in {table}", "Correct the objective or add the template")

            if execute_query("SELECT 1 FROM disables WHERE sourceType = 1 AND entry = %s", "world", (quest_id,)):
                issue("WARNING", "The quest is disabled", "Remove it from the disables table to enable it")

            conditions = execute_query(
                """SELECT ElseGroup, ConditionTypeOrReference, ConditionValue1, ConditionValue2, ConditionValue3, NegativeCondition, Comment
                   FROM conditions WHERE SourceTypeOrReferenceId = %s AND SourceEntry = %s ORDER BY ElseGroup""",
                "world", (QUEST_AVAILABLE, quest_id)
            )

            fields = ("ID", "LogTitle", "QuestLevel", "MinLevel", "QuestType", "AllowableRaces")
            return json.dumps({
                "quest": {k: quest_data[k] for k in fields},
                "requirements_and_chain": addon,
                "followed_by": followers,
                "givers": [_filled(row) for row in givers],
                "enders": enders,
                "conditions": conditions,
                "issues": issues,
                "_hint": "Use get_quest_template(quest_id, full=True) for all quest fields"
            }, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

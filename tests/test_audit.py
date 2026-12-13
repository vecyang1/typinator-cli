#!/usr/bin/env python3
"""Unit tests for invisible character and trigger collision auditing logic."""

import unittest
import sys
import os
import plistlib
import tempfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "scripts")))
from unittest.mock import patch
from typinator_cli import (
    INVISIBLE_CHARS_MAP,
    NESTED_REFERENCE_PATTERN,
    validate_nested_references,
    PrefixTrie,
    audit_rules,
    debug_trigger,
    is_word_char,
    decode_typinator_archive,
    inspect_tyset_binary_health,
    patch_tyset_binary_health,
    scan_live_binary_health,
    fix_live_binary_health,
    delete_rule,
)


class TestTypinatorAuditLogic(unittest.TestCase):
    def test_invisible_char_detection(self):
        sample_clean = "/g{delay:1.5}{tab}"
        sample_dirty_line_sep = "/g \u2028{delay:1.5}{tab}"
        sample_dirty_bom = "\ufeffhello world"
        sample_dirty_zero_width = "zero\u200bwidth"

        def find_invisible(s):
            return [desc for ch, desc in INVISIBLE_CHARS_MAP.items() if ch in s]

        self.assertEqual(find_invisible(sample_clean), [])
        self.assertIn("LINE_SEPARATOR (\\u2028)", find_invisible(sample_dirty_line_sep))
        self.assertIn("ZERO_WIDTH_NO_BREAK_SPACE (\\ufeff)", find_invisible(sample_dirty_bom))
        self.assertIn("ZERO_WIDTH_SPACE (\\u200b)", find_invisible(sample_dirty_zero_width))

    def test_invisible_char_cleanup(self):
        dirty = "/g \u2028{delay:1.5}\u200b{tab}"
        clean = dirty
        for ch in INVISIBLE_CHARS_MAP:
            clean = clean.replace(ch, "\n" if ch in ['\u2028', '\u2029'] else "")
        self.assertEqual(clean, "/g \n{delay:1.5}{tab}")

    def test_nested_reference_pattern_extraction(self):
        text = 'Prefix {"ref1"} middle {"nested_abbr_2"} suffix'
        matches = NESTED_REFERENCE_PATTERN.findall(text)
        self.assertEqual(matches, ["ref1", "nested_abbr_2"])

    @patch("typinator_cli.search_rules")
    def test_validate_nested_references_dangling(self, mock_search):
        mock_search.return_value = [
            {"abbreviation": "existing_rule", "set": "SetA", "set_enabled": True}
        ]
        warns = validate_nested_references('{"unknown_rule"}')
        self.assertEqual(len(warns), 1)
        self.assertEqual(warns[0]["type"], "dangling_nested_reference")

    @patch("typinator_cli.search_rules")
    def test_validate_nested_references_ambiguous(self, mock_search):
        mock_search.return_value = [
            {"abbreviation": "dup_rule", "set": "SetA", "set_enabled": True},
            {"abbreviation": "dup_rule", "set": "SetB", "set_enabled": True},
        ]
        warns = validate_nested_references('{"dup_rule"}')
        self.assertEqual(len(warns), 1)
        self.assertEqual(warns[0]["type"], "ambiguous_nested_reference")
        self.assertEqual(warns[0]["active_in_sets"], ["SetA", "SetB"])

    def test_validate_nested_references_circular(self):
        warns = validate_nested_references('{"self_rule"}', current_abbr="self_rule")
        self.assertEqual(len(warns), 1)
        self.assertEqual(warns[0]["type"], "circular_nested_reference")

    def test_prefix_trie_operations(self):
        trie = PrefixTrie()
        trie.insert({"abbreviation": "img", "set": "Midjourney", "whole_word": False})
        trie.insert({"abbreviation": "im", "set": "Midjourney", "whole_word": False})

        prefixes = trie.find_prefixes("img⇧")
        abbrs = [p["abbreviation"] for p in prefixes]
        self.assertIn("im", abbrs)
        self.assertIn("img", abbrs)

        extensions = trie.find_extensions("im")
        ext_abbrs = [e["abbreviation"] for e in extensions]
        self.assertIn("img", ext_abbrs)

    @patch("typinator_cli.search_rules")
    def test_audit_prefix_collision_non_whole_word(self, mock_search):
        mock_search.return_value = [
            {"abbreviation": "img", "set": "Midjourney", "set_enabled": True, "set_priority": 0, "rule_index": 0, "whole_word": False, "expansion": "/imagine "},
            {"abbreviation": "img⇧", "set": "AI prompt", "set_enabled": True, "set_priority": 1, "rule_index": 0, "whole_word": False, "expansion": "/image-gen-with-api"}
        ]
        res = audit_rules()
        prefix_issues = [i for i in res["details"] if i["type"] == "prefix_collision"]
        self.assertEqual(len(prefix_issues), 1)
        issue = prefix_issues[0]
        self.assertEqual(issue["disabled_set"], "AI prompt")
        self.assertEqual(issue["disabled_abbreviation"], "img⇧")
        self.assertEqual(issue["shadowed_by_set"], "Midjourney")
        self.assertEqual(issue["shadowed_by_abbreviation"], "img")
        self.assertEqual(issue["reason"], 'Disabled by "img" of set "Midjourney".')

    @patch("typinator_cli.search_rules")
    def test_audit_prefix_collision_whole_word_with_delimiter(self, mock_search):
        mock_search.return_value = [
            {"abbreviation": "test", "set": "SetA", "set_enabled": True, "set_priority": 0, "rule_index": 0, "whole_word": True, "expansion": "val"},
            {"abbreviation": "test⇧", "set": "SetB", "set_enabled": True, "set_priority": 1, "rule_index": 0, "whole_word": False, "expansion": "val2"}
        ]
        res = audit_rules()
        prefix_issues = [i for i in res["details"] if i["type"] == "prefix_collision"]
        self.assertEqual(len(prefix_issues), 1)
        self.assertEqual(prefix_issues[0]["disabled_abbreviation"], "test⇧")

    @patch("typinator_cli.search_rules")
    def test_audit_prefix_collision_whole_word_with_word_char_no_collision(self, mock_search):
        mock_search.return_value = [
            {"abbreviation": "cat", "set": "SetA", "set_enabled": True, "set_priority": 0, "rule_index": 0, "whole_word": True, "expansion": "feline"},
            {"abbreviation": "catch", "set": "SetB", "set_enabled": True, "set_priority": 1, "rule_index": 0, "whole_word": False, "expansion": "grab"}
        ]
        res = audit_rules()
        prefix_issues = [i for i in res["details"] if i["type"] == "prefix_collision"]
        self.assertEqual(len(prefix_issues), 0)

    @patch("typinator_cli.search_rules")
    def test_audit_prefix_collision_set_filter(self, mock_search):
        mock_search.return_value = [
            {"abbreviation": "img", "set": "Midjourney", "set_enabled": True, "set_priority": 0, "rule_index": 0, "whole_word": False, "expansion": "/imagine "},
            {"abbreviation": "img⇧", "set": "AI prompt", "set_enabled": True, "set_priority": 1, "rule_index": 0, "whole_word": False, "expansion": "/image-gen-with-api"},
            {"abbreviation": "unrelated", "set": "Other", "set_enabled": True, "set_priority": 2, "rule_index": 0, "whole_word": False, "expansion": "x"}
        ]
        res = audit_rules(set_name="AI prompt")
        self.assertEqual(len(res["details"]), 1)
        self.assertEqual(res["details"][0]["disabled_abbreviation"], "img⇧")

    @patch("typinator_cli.search_rules")
    def test_audit_empty_abbreviation(self, mock_search):
        mock_search.return_value = [
            {"abbreviation": "", "set": "Temporary", "set_enabled": True, "set_priority": 0, "rule_index": 0, "whole_word": False, "expansion": "empty_trigger"}
        ]
        res = audit_rules()
        empty_issues = [i for i in res["details"] if i["type"] == "empty_abbreviation"]
        self.assertEqual(len(empty_issues), 1)

    @patch("typinator_cli.search_rules")
    @patch("typinator_cli.get_rule")
    def test_debug_trigger_conflicted(self, mock_get, mock_search):
        mock_search.return_value = [
            {"abbreviation": "img", "set": "Midjourney", "set_enabled": True, "set_priority": 0, "rule_index": 0, "whole_word": False, "expansion": "/imagine "},
            {"abbreviation": "img⇧", "set": "AI prompt", "set_enabled": True, "set_priority": 1, "rule_index": 0, "whole_word": False, "expansion": "/image-gen-with-api"}
        ]
        mock_get.return_value = {
            "set": "AI prompt", "abbreviation": "img⇧", "expansion": "/image-gen-with-api",
            "description": "Slash command", "whole_word": False, "expansion_count": 0, "id": "123"
        }
        res = debug_trigger("img⇧")
        self.assertEqual(res["mode"], "inspection")
        self.assertEqual(res["rules"][0]["status"], "DISABLED")
        self.assertEqual(len(res["rules"][0]["shadowed_by"]), 1)
        self.assertEqual(res["rules"][0]["shadowed_by"][0]["shadowed_by_set"], "Midjourney")

    @patch("typinator_cli.search_rules")
    def test_debug_trigger_preflight(self, mock_search):
        mock_search.return_value = [
            {"abbreviation": "img", "set": "Midjourney", "set_enabled": True, "set_priority": 0, "rule_index": 0, "whole_word": False, "expansion": "/imagine "}
        ]
        clean_res = debug_trigger("clean_trigger")
        self.assertEqual(clean_res["mode"], "preflight_simulation")
        self.assertTrue(clean_res["is_safe"])

    @patch("typinator_cli.search_rules")
    @patch("typinator_cli.get_rule")
    def test_debug_trigger_slash_command_match(self, mock_get, mock_search):
        mock_search.return_value = [
            {"abbreviation": "bo⇧", "set": "AI prompt", "set_enabled": True, "set_priority": 15, "rule_index": 0, "whole_word": False, "expansion": "/boost{delay:0.25}{tab}", "description": ""},
            {"abbreviation": "bs⇧", "set": "Urls(browswers)", "set_enabled": True, "set_priority": 17, "rule_index": 5, "whole_word": False, "expansion": "/boost{delay:0.25}{tab}", "description": ""}
        ]
        mock_get.side_effect = lambda s, a: {
            "set": s, "abbreviation": a, "expansion": "/boost{delay:0.25}{tab}", "description": "", "whole_word": False, "expansion_count": 0, "id": "1"
        }
        res = debug_trigger("/boost")
        self.assertEqual(res["mode"], "inspection")
        self.assertEqual(res["matched_by"], "expansion")
        self.assertEqual(len(res["rules"]), 2)
        abbrs = [r["abbreviation"] for r in res["rules"]]
        self.assertIn("bo⇧", abbrs)
        self.assertIn("bs⇧", abbrs)
        self.assertTrue(res["preflight"]["is_safe"])

    @patch("typinator_cli.search_rules")
    @patch("typinator_cli.get_rule")
    def test_debug_trigger_related_rules(self, mock_get, mock_search):
        mock_search.return_value = [
            {"abbreviation": "bo⇧", "set": "AI prompt", "set_enabled": True, "set_priority": 15, "rule_index": 0, "whole_word": False, "expansion": "/boost{delay:0.25}{tab}", "description": ""},
            {"abbreviation": "bs⇧", "set": "Urls(browswers)", "set_enabled": True, "set_priority": 17, "rule_index": 5, "whole_word": False, "expansion": "/boost{delay:0.25}{tab}", "description": ""}
        ]
        mock_get.side_effect = lambda s, a: {
            "set": s, "abbreviation": a, "expansion": "/boost{delay:0.25}{tab}", "description": "", "whole_word": False, "expansion_count": 5, "id": "1"
        }
        res = debug_trigger("bo⇧")
        self.assertEqual(res["mode"], "inspection")
        self.assertEqual(res["matched_by"], "abbreviation")
        self.assertEqual(len(res["rules"]), 1)
        rel = res["rules"][0].get("related_rules", [])
        self.assertEqual(len(rel), 1)
        self.assertEqual(rel[0]["abbreviation"], "bs⇧")
        self.assertEqual(rel[0]["set"], "Urls(browswers)")

    @patch("typinator_cli.run_applescript")
    def test_get_rule_delimiter_safety(self, mock_as):
        mock_as.return_value = "test_abbr===TYPINATOR_FIELD_DELIMITER===col1\tcol2\tcol3===TYPINATOR_FIELD_DELIMITER===desc with\ttabs===TYPINATOR_FIELD_DELIMITER===rule-123===TYPINATOR_FIELD_DELIMITER===false===TYPINATOR_FIELD_DELIMITER===42"
        from typinator_cli import get_rule
        rule = get_rule("SetA", "test_abbr")
        self.assertIsNotNone(rule)
        self.assertEqual(rule["abbreviation"], "test_abbr")
        self.assertEqual(rule["expansion"], "col1\tcol2\tcol3")
        self.assertEqual(rule["description"], "desc with\ttabs")
        self.assertEqual(rule["expansion_count"], 42)

    @patch("typinator_cli.set_rule_expansion")
    @patch("typinator_cli.search_rules")
    def test_audit_reversed_tab_delay_and_malformed_nested_ref(self, mock_search, mock_set):
        mock_search.return_value = [
            {
                "abbreviation": "pp⇧",
                "set": "AI prompt",
                "set_enabled": True,
                "set_priority": 0,
                "rule_index": 0,
                "whole_word": False,
                "expansion": "/plan{tab}{delay:0.25}",
            },
            {
                "abbreviation": "ct⌘",
                "set": "AI prompt",
                "set_enabled": True,
                "set_priority": 0,
                "rule_index": 1,
                "whole_word": False,
                "expansion": '{{"ct⇧"}}\n{return}',
            },
            {
                "abbreviation": "ct⇧",
                "set": "AI prompt",
                "set_enabled": True,
                "set_priority": 0,
                "rule_index": 2,
                "whole_word": False,
                "expansion": "clean prompt",
            },
        ]
        res = audit_rules(fix=True)
        issue_types = [i["type"] for i in res["details"]]
        self.assertIn("reversed_tab_delay", issue_types)
        self.assertIn("malformed_nested_reference", issue_types)
        self.assertEqual(res["fixed"], 2)

    @patch("typinator_cli.search_rules")
    def test_audit_multi_tab_paste_hazard(self, mock_search):
        mock_search.return_value = [
            {
                "abbreviation": "eg⇧",
                "set": "Urls(browswers)",
                "set_enabled": True,
                "set_priority": 0,
                "rule_index": 0,
                "whole_word": False,
                "expansion": " /ego-browser " + ("x" * 180),
            },
            {
                "abbreviation": "1p⇧",
                "set": "Urls(browswers)",
                "set_enabled": True,
                "set_priority": 0,
                "rule_index": 1,
                "whole_word": False,
                "expansion": " /1password{delay:0.25}{tab} if need; ",
            },
            {
                "abbreviation": "gf⇧",
                "set": "AI prompt",
                "set_enabled": True,
                "set_priority": 1,
                "rule_index": 0,
                "whole_word": False,
                "expansion": " /graphify{delay:0.25}{tab}",
            },
            {
                "abbreviation": "wc⇧",
                "set": "AI prompt",
                "set_enabled": True,
                "set_priority": 1,
                "rule_index": 1,
                "whole_word": False,
                "expansion": " /wheel-check{delay:0.25}{tab} " + ("y" * 250) + ' {"1p⇧"}{"gf⇧"}',
            },
        ]
        res = audit_rules()
        hazards = [i for i in res["details"] if i["type"] == "multi_tab_paste_hazard"]
        hazard_abbrs = [h["abbreviation"] for h in hazards]
        # eg⇧ uses a plain trailing space with 0 {delay:...}{tab} -> SAFE
        self.assertNotIn("eg⇧", hazard_abbrs)
        # Any rule containing {delay:...}{tab} (directly or via nested expansion) jumps focus in Paseo -> HAZARD
        self.assertIn("1p⇧", hazard_abbrs)
        self.assertIn("gf⇧", hazard_abbrs)
        self.assertIn("wc⇧", hazard_abbrs)

    def _build_synthetic_tyset_index(self, set_name="Product Names", subscribed=True, rules=None):
        """Construct an obfuscated NSKeyedArchiver bplist00 `.tyset/Index` for unit tests."""
        rules = rules or [
            {"abbreviation": "TomTom", "expansion": "TomTom", "status": 0, "strikeThrough": True},
            {"abbreviation": "Dropbox", "expansion": "Dropbox", "status": 200},
            {"abbreviation": "GitHub", "expansion": "GitHub", "status": 0},
        ]
        objects = ["$null"]
        # 1: root set dict
        objects.append({})
        # 2: set name
        objects.append(set_name)
        # 3: options dict
        opt_keys = []
        opt_vals = []
        if subscribed:
            objects.append("subscribe")
            opt_keys.append(plistlib.UID(len(objects) - 1))
            objects.append("https://www.ergonis.com/subscriptions/productnames.typubset")
            opt_vals.append(plistlib.UID(len(objects) - 1))
        objects.append({"NS.keys": opt_keys, "NS.objects": opt_vals})
        opts_uid = plistlib.UID(len(objects) - 1)

        rule_uids = []
        for r in rules:
            objects.append(r["abbreviation"])
            abbr_uid = plistlib.UID(len(objects) - 1)
            objects.append(r["expansion"])
            exp_uid = plistlib.UID(len(objects) - 1)
            entry = {"abbreviation": abbr_uid, "expansion": exp_uid, "status": r.get("status", 0)}
            if r.get("strikeThrough"):
                entry["strikeThrough"] = True
            objects.append(entry)
            rule_uids.append(plistlib.UID(len(objects) - 1))

        objects.append({"NS.objects": rule_uids})
        abbr_list_uid = plistlib.UID(len(objects) - 1)

        objects[1] = {
            "name": plistlib.UID(2),
            "options": opts_uid,
            "abbreviations": abbr_list_uid,
        }
        pl = {
            "$version": 100000,
            "$archiver": "NSKeyedArchiver",
            "$top": {"set": plistlib.UID(1)},
            "$objects": objects,
        }
        return decode_typinator_archive(plistlib.dumps(pl, fmt=plistlib.FMT_BINARY))

    def test_inspect_and_patch_tyset_binary_health(self):
        raw = self._build_synthetic_tyset_index()
        info = inspect_tyset_binary_health(raw, set_name="Product Names")
        self.assertTrue(info["is_subscribed"])
        self.assertIn("ergonis.com", info["subscribe_url"])
        self.assertEqual([r["abbreviation"] for r in info["strikethrough_rules"]], ["TomTom"])
        self.assertEqual([(r["abbreviation"], r["status"]) for r in info["stale_status_rules"]], [("Dropbox", 200)])

        patched_raw, stats = patch_tyset_binary_health(raw)
        self.assertEqual(stats, {"cleared_strikethrough": 1, "cleared_stale_status": 1})

        after = inspect_tyset_binary_health(patched_raw, set_name="Product Names")
        self.assertTrue(after["is_subscribed"])
        self.assertEqual(after["strikethrough_rules"], [])
        self.assertEqual(after["stale_status_rules"], [])

    @patch("typinator_cli.search_rules")
    def test_audit_detects_binary_strikethrough_and_stale_status(self, mock_search):
        with tempfile.TemporaryDirectory() as tmpdir:
            tyset_dir = os.path.join(tmpdir, "Product Names.tyset")
            os.makedirs(tyset_dir)
            with open(os.path.join(tyset_dir, "Index"), "wb") as f:
                f.write(self._build_synthetic_tyset_index(set_name="Product Names"))

            mock_search.return_value = [
                {"abbreviation": "TomTom", "set": "Product Names", "set_enabled": True, "set_priority": 0, "rule_index": 0, "whole_word": True, "expansion": "TomTom"},
                {"abbreviation": "Dropbox", "set": "Product Names", "set_enabled": True, "set_priority": 0, "rule_index": 1, "whole_word": True, "expansion": "Dropbox"},
            ]
            res = audit_rules(live_sets_dir=tmpdir)
            types = [d["type"] for d in res["details"]]
            self.assertIn("strikethrough_disabled", types)
            self.assertIn("stale_binary_status", types)

            # Filtering to another set excludes Product Names binary issues
            res_other = audit_rules(set_name="OtherSet", live_sets_dir=tmpdir)
            self.assertEqual(res_other["issues_found"], 0)

    @patch("typinator_cli.is_typinator_running", return_value=False)
    def test_fix_live_binary_health_patches_and_noops_when_clean(self, _mock_running):
        with tempfile.TemporaryDirectory() as tmpdir:
            tyset_dir = os.path.join(tmpdir, "Product Names.tyset")
            os.makedirs(tyset_dir)
            idx_path = os.path.join(tyset_dir, "Index")
            with open(idx_path, "wb") as f:
                f.write(self._build_synthetic_tyset_index(set_name="Product Names"))

            res = fix_live_binary_health(live_sets_dir=tmpdir)
            self.assertEqual(res["cleared_strikethrough"], 1)
            self.assertEqual(res["cleared_stale_status"], 1)
            self.assertEqual(res["patched_sets"], ["Product Names"])
            self.assertEqual(scan_live_binary_health(live_sets_dir=tmpdir), [])

            # Second run should cleanly no-op
            res2 = fix_live_binary_health(live_sets_dir=tmpdir)
            self.assertEqual(res2["patched_sets"], [])

    @patch("typinator_cli.record_mutation_journal")
    @patch("typinator_cli.get_set_subscription_info")
    @patch("typinator_cli.run_applescript", return_value="OK")
    @patch("typinator_cli.get_rule")
    def test_delete_rule_raises_on_subscribed_set_silent_noop(
        self, mock_get, _mock_osa, mock_sub, mock_journal
    ):
        existing_rule = {"set": "Product Names", "abbreviation": "TomTom", "expansion": "TomTom"}
        # Rule still present after OSA delete returns "OK"
        mock_get.side_effect = [existing_rule, existing_rule]
        mock_sub.return_value = {
            "set": "Product Names",
            "is_subscribed": True,
            "subscribe_url": "https://www.ergonis.com/subscriptions/productnames.typubset",
        }
        with self.assertRaises(RuntimeError) as ctx:
            delete_rule("Product Names", "TomTom")
        self.assertIn("subscribed set", str(ctx.exception))
        self.assertIn("strikeThrough", str(ctx.exception))
        mock_journal.assert_not_called()

    @patch("typinator_cli.record_mutation_journal")
    @patch("typinator_cli.run_applescript", return_value="OK")
    @patch("typinator_cli.get_rule")
    def test_delete_rule_succeeds_when_verified_removed(self, mock_get, _mock_osa, mock_journal):
        existing_rule = {"set": "AI", "abbreviation": "tmp⇧", "expansion": "test"}
        mock_get.side_effect = [existing_rule, None]
        self.assertTrue(delete_rule("AI", "tmp⇧"))
        mock_journal.assert_called_once()


if __name__ == '__main__':
    unittest.main()


"""The dashboard must match docs/DESIGN.md (decisions #115 and #116).

DESIGN.md is the single source of truth for how the dashboard looks. These tests read the colour table from it
and check the stylesheet in flickrsync/dashboard.html: the tokens match, the dark theme has the same names,
and nothing outside the token block uses a colour, font size, radius or shadow that DESIGN.md does not list.
A failure means the app drifted from the design. Change the mockup and DESIGN.md first, then the app."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DESIGN = (ROOT / "docs" / "DESIGN.md").read_text(encoding="utf-8")
HTML = (ROOT / "flickrsync" / "dashboard.html").read_text(encoding="utf-8")
CSS = re.search(r"<style>(.*?)</style>", HTML, re.S).group(1)

ALLOWED_RADIUS = {"0", "4px", "8px", "10px", "12px", "999px"}
ALLOWED_SPACING = {0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 24, 28, 32, 34, 40, 44, 48}   # px; DESIGN.md's scale plus the few in-between values the approved screens use


def design_tokens():
    """{'--bg': '#F6F7F9', ...} from the 'Colour (light)' table."""
    section = DESIGN.split("### Colour (light)")[1].split("###")[0]
    out = {}
    for line in section.splitlines():
        m = re.match(r"\|\s*(`--[^|]+?)\s*\|\s*(`[^|]+?)\s*\|", line)
        if not m:
            continue
        names = re.findall(r"--[a-z0-9]+", m.group(1))
        values = re.findall(r"`([^`]+)`", m.group(2))
        assert len(names) == len(values), line
        out.update(zip(names, values))
    return out


def blocks():
    """(light variable block, dark variable block) as {name: value}."""
    light = re.search(r":root\s*\{\s*color-scheme:[^;]*;(.*?)\}\s*@media", CSS, re.S).group(1)
    dark = re.search(r"@media \(prefers-color-scheme: dark\)\s*\{\s*:root\s*\{(.*?)\}\s*\}", CSS, re.S).group(1)
    pick = lambda text: dict(re.findall(r"(--[a-z0-9]+)\s*:\s*([^;]+);", text))
    return pick(light), pick(dark)


def norm(v):
    return re.sub(r"\s+", "", v).upper()


def rules_outside_tokens():
    """The stylesheet with both variable blocks removed."""
    text = re.sub(r"@media \(prefers-color-scheme: dark\)\s*\{\s*:root\s*\{.*?\}\s*\}", "", CSS, flags=re.S)
    return re.sub(r":root\s*\{.*?\}", "", text, flags=re.S)


class Tokens(unittest.TestCase):
    def test_design_table_was_read(self):
        self.assertGreaterEqual(len(design_tokens()), 25)

    def test_light_block_matches_the_table(self):
        light, _ = blocks()
        for name, value in design_tokens().items():
            self.assertIn(name, light, name + " is in DESIGN.md but not in the stylesheet")
            self.assertEqual(norm(light[name]), norm(value), name + " differs from DESIGN.md")

    def test_stylesheet_has_no_token_the_design_does_not_list(self):
        light, _ = blocks()
        self.assertEqual(sorted(set(light) - set(design_tokens())), [], "a variable in the stylesheet is not in DESIGN.md")

    def test_dark_block_has_the_same_names(self):
        light, dark = blocks()
        self.assertEqual(sorted(light), sorted(dark))

    def test_dark_theme_keeps_text_readable_on_the_blue_button(self):
        _, dark = blocks()
        self.assertEqual(norm(dark["--onfill"]), "#FFFFFF")
        self.assertEqual(norm(dark["--fill"]), "#2F6AE0")   # DESIGN.md, Dark theme


class NothingOffTheMenu(unittest.TestCase):
    def test_no_colour_literal_outside_the_token_block(self):
        body = rules_outside_tokens()
        self.assertEqual(re.findall(r"#[0-9A-Fa-f]{3,8}\b", body), [], "use a variable from DESIGN.md, not a colour")
        self.assertEqual(re.findall(r"\brgba?\(", body), [], "use a variable from DESIGN.md, not a colour")

    def test_no_colour_literal_in_the_page_script_styles(self):
        script = HTML[HTML.index("<script>"):]
        for style in re.findall(r'style: "([^"]*)"', script) + re.findall(r'style="([^"]*)"', HTML[:HTML.index("<script>")]):
            self.assertIsNone(re.search(r"#[0-9A-Fa-f]{3,8}\b|rgba?\(", style), style)

    def test_font_sizes_are_from_the_list(self):
        allowed = set(int(x) for x in re.search(r"Allowed sizes \(px\): ([\d, ]+)\.", DESIGN).group(1).replace(" ", "").split(",") if x)
        used = set(float(x) for x in re.findall(r"font-size:\s*([\d.]+)px", HTML))
        self.assertEqual(sorted(used - allowed), [], "font size not in DESIGN.md")

    def test_radii_are_from_the_list(self):
        used = set(v.strip() for m in re.findall(r"border-radius:\s*([^;}]+)", rules_outside_tokens()) for v in [m])
        self.assertEqual(sorted(used - ALLOWED_RADIUS), [], "radius not in DESIGN.md")

    def test_shadows_are_the_one_shadow(self):
        used = set(v.strip() for v in re.findall(r"box-shadow:\s*([^;}]+)", rules_outside_tokens()))
        self.assertEqual(sorted(used - {"0 1px 2px var(--shadow)", "none"}), [], "DESIGN.md allows one shadow")

    def test_every_variable_used_is_defined(self):
        light, _ = blocks()
        used = set(re.findall(r"var\((--[a-z0-9]+)\)", HTML))
        self.assertEqual(sorted(used - set(light)), [])

    def test_fonts_are_the_three_in_the_design(self):
        stacks = set(re.findall(r"font-family:\s*([^;}]+)", rules_outside_tokens()))
        for s in stacks:
            self.assertTrue(any(f in s for f in ("Space Grotesk", "Inter", "JetBrains Mono", "inherit")), s)


class Structure(unittest.TestCase):
    def test_page_width_and_gutter(self):
        self.assertIn("max-width:1280px", re.sub(r"\s+", "", CSS))

    def test_every_tab_starts_with_a_page_title(self):
        script = HTML[HTML.index("<script>"):]
        # DESIGN.md, Page structure: a page title outside any card. Each built tab calls pageHead or draws its own h1.
        # (Overview is the one exception: it opens with the Flickr library card.)
        for name in ("mountFolders", "mountSkipped", "mountReview", "mountBackups", "mountSettings"):
            body = script[script.index("function " + name):]
            body = body[:body.index("\nfunction ", 10)] if "\nfunction " in body[10:] else body
            self.assertTrue('h1' in body or "pageHead(" in body, name + " has no page title")

    def test_buttons_are_at_least_44_high(self):
        self.assertIn("min-height:44px", re.sub(r"\s+", "", CSS))

    def test_the_markup_never_uses_a_literal_colour_attribute(self):
        self.assertIsNone(re.search(r'(?:fill|stroke|color)="#', HTML))


if __name__ == "__main__":
    unittest.main()

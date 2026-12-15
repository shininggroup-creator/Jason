"""Static checks only. No launcher, Explorer, browser, network or real paths."""
from pathlib import Path
import re
import unittest


LAUNCHER = Path(__file__).with_name("Quick-Start.cmd")


class QuickStart(unittest.TestCase):
    def startup(self):
        return LAUNCHER.read_bytes().decode("ascii").splitlines()

    def test_plain_cmd(self):
        raw = LAUNCHER.read_bytes()
        self.assertTrue(raw.endswith(b"\r\n"))
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
        self.assertNotIn(b"\r", raw.replace(b"\r\n", b""))
        lines = self.startup()
        self.assertEqual(lines[:4], [
            "@echo off", "setlocal EnableExtensions DisableDelayedExpansion",
            'set "TARGET=%~dp0Secretary.html"', "setlocal EnableDelayedExpansion"])
        # Never expand arguments or insert a path into a reparsed CALL.
        self.assertEqual([x for x in lines if re.search(r"%(?:\*|~?[0-9])", x)], [])
        self.assertEqual([x for x in lines if x.startswith("call ")], ["call :localPath"] * 2)

    def test_fixed_targets_and_order(self):
        lines = self.startup()
        page = 'start "" "!TARGET!" >nul 2>&1 || goto manual'
        folder = 'start "" "!SystemRoot!\\explorer.exe" /select,"!TARGET!" >nul 2>&1'
        self.assertEqual([x for x in lines if x.startswith("start ")], [page, folder])
        i = lines.index(page)
        j = lines.index(folder)
        self.assertEqual(lines[i-3:i], [
            "call :localPath", "if errorlevel 1 goto manual",
            'if not "!ATTR:~0,1!"=="-" goto manual'])
        self.assertEqual(lines[i+1:j], [
            "if not defined LOCALAPPDATA exit /b 0",
            'set "TARGET=!LOCALAPPDATA!\\WeChatSecretary"',
            "call :localPath", "if errorlevel 1 exit /b 0",
            'if /i not "!ATTR:~0,1!"=="d" exit /b 0'])
        self.assertEqual(lines[j+1], "exit /b 0")
        self.assertEqual([x for x in lines if x.startswith('set "TARGET=')], [
            'set "TARGET=%~dp0Secretary.html"', 'set "TARGET=!LOCALAPPDATA!\\WeChatSecretary"'])

    def test_quoted_templates_with_synthetic_paths(self):
        # Check substitution boundaries only. This does not run or emulate cmd.exe.
        lines = self.startup()
        page, select = [line for line in lines if line.startswith('start ')]
        html, data = [line[len('set "TARGET='):-1] for line in lines if line.startswith('set "TARGET=')]
        for path in (r'C:\Users\Demo User', r'D:\测试 资料 (A&B) !100% ^ 试用', r'e:\example, two'):
            with self.subTest(path=path):
                document = html.replace('%~dp0', path + '\\')
                directory = data.replace('!LOCALAPPDATA!', path)
                self.assertEqual(page.replace('!TARGET!', document),
                                 f'start "" "{path}\\Secretary.html" >nul 2>&1 || goto manual')
                self.assertEqual(select.replace('!TARGET!', directory),
                                 f'start "" "!SystemRoot!\\explorer.exe" /select,"{path}\\WeChatSecretary" >nul 2>&1')
        self.assertIn('if /i not "!__APPDIR__!"=="!SystemRoot!\\System32\\" '
                      'if /i not "!__APPDIR__!"=="!SystemRoot!\\SysWOW64\\" goto manual', lines)

    def test_local_volume_and_component_guards(self):
        lines = self.startup()
        self.assertIn('if not "!SystemRoot:~1,2!"==":\\" goto manual', lines)
        self.assertIn('set "__APPDIR__="', lines)
        self.assertIn('cd /d "!__APPDIR__!" >nul 2>&1 || goto manual', lines)
        guard = lines[lines.index(":localPath"):]
        expected = [
            'for %%D in (' + ' '.join("ABCDEFGHIJKLMNOPQRSTUVWXYZ") +
            ') do if /i "!TARGET:~0,3!"=="%%D:\\" set "DRIVE=%%D:"',
            'if not defined DRIVE exit /b 1',
            '"!__APPDIR__!mountvol.exe" !DRIVE!\\ /L >nul 2>&1 || exit /b 1',
            'if not "!TARGET!"=="!TARGET:"=!" exit /b 1',
            'if "!CHAR!"=="*" exit /b 1', 'if "!CHAR!"=="?" exit /b 1',
            'if "!CHAR!"==":" exit /b 1', 'if "!CHAR!"=="/" exit /b 1',
            'if not defined PART exit /b 1',
            'if "!PART:~-1!"=="." exit /b 1', 'if "!PART:~-1!"==" " exit /b 1',
            'for %%F in ("!BASE!!PART!") do set "ATTR=%%~aF"',
            'if not defined ATTR exit /b 1',
            'if not "!ATTR:l=!"=="!ATTR!" exit /b 1',
            'if not "!ATTR:o=!"=="!ATTR!" exit /b 1',
            'if not defined REST exit /b 0',
            'if /i not "!ATTR:~0,1!"=="d" exit /b 1',
            'set "BASE=!BASE!!PART!\\"',
        ]
        self.assertEqual([line for line in guard if line in expected], expected)
        self.assertEqual(guard.count("if not defined REST exit /b 0"), 1)
        self.assertIn('set "DRIVE="', guard[:guard.index(expected[0])])
        self.assertIn('set "ATTR="', guard[:guard.index(expected[11])])

    def test_no_other_commands_or_output_files(self):
        allowed = {"@echo", "setlocal", "set", "if", "goto", "call", "exit", "cd",
                   "for", "start", "echo", "pause", '"!__APPDIR__!mountvol.exe"'}
        for line in self.startup():
            if not line or line.startswith((':', 'rem ')):
                continue
            self.assertIn(line.split()[0], allowed)
            raw = line.replace(' >nul 2>&1', '').replace(' || ', ' ')
            self.assertNotRegex(raw, r'[<>|&^]')
            self.assertNotRegex(raw.lower(), r'(?<!\w)(?:python|powershell|cmd|cscript|wscript|curl|mshta|reg|copy|del|erase|move|mkdir|rmdir|pushd|net)(?:\.exe)?\b')
        self.assertNotIn(r'\\', '\n'.join(self.startup()))


if __name__ == "__main__":
    unittest.main()

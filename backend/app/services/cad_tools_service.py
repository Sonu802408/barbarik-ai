import importlib.util
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict

from app.core.exceptions import ServiceUnavailableError


class CadToolIntegrationService:
    """Detects and invokes genuine external CAD engines (FreeCAD, OpenSCAD, OCCT/cadquery) and 3D AI services."""

    @staticmethod
    def _find_binary(env_var: str, candidates: list[str]) -> str | None:
        custom = os.environ.get(env_var, "").strip()
        if custom and Path(custom).exists():
            return custom
        for name in candidates:
            found = shutil.which(name)
            if found:
                return found
        return None

    @staticmethod
    def detect_capabilities() -> Dict[str, Any]:
        freecad_cmd = CadToolIntegrationService._find_binary(
            "FREECAD_CMD_PATH", ["FreeCADCmd", "freecadcmd", "freecad"]
        )
        openscad_bin = CadToolIntegrationService._find_binary(
            "OPENSCAD_PATH", ["openscad", "openscad.com"]
        )
        has_ocp = bool(importlib.util.find_spec("OCP"))
        has_cadquery = bool(importlib.util.find_spec("cadquery"))
        step_supported = bool(freecad_cmd or has_ocp or has_cadquery)

        meshy_configured = bool(os.environ.get("MESHY_API_KEY", "").strip())
        tripo_configured = bool(os.environ.get("TRIPO_API_KEY", "").strip())

        return {
            "external_cad_tools": {
                "freecad": {
                    "installed": bool(freecad_cmd),
                    "executable": freecad_cmd,
                    "capabilities": ["STEP export", "B-Rep solid operations"] if freecad_cmd else [],
                },
                "openscad": {
                    "installed": bool(openscad_bin),
                    "executable": openscad_bin,
                    "capabilities": ["CSG parametric compilation to STL/OBJ/3MF"] if openscad_bin else [],
                },
                "opencascade_python": {
                    "installed": has_ocp or has_cadquery,
                    "libraries": {"OCP": has_ocp, "cadquery": has_cadquery},
                },
            },
            "external_3d_ai_providers": {
                "meshy": {"configured": meshy_configured, "env_var": "MESHY_API_KEY"},
                "tripo": {"configured": tripo_configured, "env_var": "TRIPO_API_KEY"},
            },
            "supported_export_formats": {
                "stl": {"supported": True, "engine": "BARBARIK Numpy Mesh Builder (Binary STL)", "notes": "Watertight triangle mesh"},
                "obj": {"supported": True, "engine": "BARBARIK Wavefront OBJ Writer", "notes": "Grouped meshes with normals"},
                "glb": {"supported": True, "engine": "BARBARIK glTF 2.0 Binary Writer", "notes": "Preserves assembly hierarchy & PBR materials"},
                "3mf": {"supported": True, "engine": "BARBARIK OPC/XML 3MF Writer", "notes": "Millimeter scale & component assembly"},
                "scad": {"supported": True, "engine": "BARBARIK Parametric OpenSCAD Generator", "notes": "Editable parametric .scad source"},
                "fcmacro": {"supported": True, "engine": "BARBARIK FreeCAD Python Macro Generator", "notes": "Executable in FreeCAD / FreeCADCmd"},
                "json": {"supported": True, "engine": "Native BARBARIK 3D Scene Format", "notes": "Full parametric & joint hierarchy"},
                "step": {
                    "supported": step_supported,
                    "engine": "FreeCADCmd / OpenCASCADE (OCP)" if step_supported else "Unavailable",
                    "notes": (
                        "Genuine ISO-10303-21 STEP export via installed CAD kernel"
                        if step_supported
                        else "Requires FreeCADCmd (FREECAD_CMD_PATH) or cadquery/OCP installed on host. Fake STEP renaming is never performed."
                    ),
                },
            },
        }

    @staticmethod
    def convert_macro_to_step(freecad_macro_source: str) -> bytes:
        """Execute FreeCADCmd headless to produce a genuine ISO-10303-21 STEP file, if installed."""
        caps = CadToolIntegrationService.detect_capabilities()
        freecad_cmd = caps["external_cad_tools"]["freecad"]["executable"]
        if not freecad_cmd:
            raise ServiceUnavailableError(
                "STEP export requires FreeCADCmd or OpenCASCADE (cadquery/OCP) installed on this workstation. "
                "Export STL, OBJ, GLB, 3MF, OpenSCAD (.scad), or FreeCAD (.FCMacro) instead, or install FreeCAD.",
                code="CAD_TOOL_UNAVAILABLE",
                details={"required_tools": ["FreeCADCmd", "cadquery/OCP"]},
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            out_step = tmp / "assembly.step"
            script_path = tmp / "export_step.py"
            wrapped = (
                freecad_macro_source
                + "\nimport Import\n"
                + f"Import.export(doc.Objects, r'{out_step.as_posix()}')\n"
            )
            script_path.write_text(wrapped, encoding="utf-8")
            proc = subprocess.run(
                [freecad_cmd, str(script_path)],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if proc.returncode != 0 or not out_step.exists():
                raise ServiceUnavailableError(
                    "FreeCADCmd failed while generating STEP geometry.",
                    code="CAD_EXPORT_FAILED",
                    details={"stderr": proc.stderr[:400]},
                )
            return out_step.read_bytes()

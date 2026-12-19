import React, { useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { Grid, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { OBJLoader } from "three/examples/jsm/loaders/OBJLoader.js";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import {
  Box,
  Download,
  Loader2,
  Maximize2,
  Minimize2,
  RotateCcw,
  RotateCw,
  Grid3X3,
} from "lucide-react";
import { api } from "../lib/api";

interface InlineModel3DViewerProps {
  workspaceId: string;
  filePath: string;
  previewToken?: string | null;
}

interface ParsedModelState {
  object: THREE.Object3D;
  rawSize: [number, number, number];
  buffer: ArrayBuffer;
}

function normalizeAndStyleObject(root: THREE.Object3D): [number, number, number] {
  const defaultMat = new THREE.MeshStandardMaterial({
    color: "#38bdf8",
    metalness: 0.35,
    roughness: 0.38,
    side: THREE.DoubleSide,
  });

  root.traverse((child) => {
    if (child instanceof THREE.Mesh) {
      if (child.geometry && !child.geometry.attributes.normal) {
        child.geometry.computeVertexNormals();
      }
      child.castShadow = true;
      child.receiveShadow = true;
      if (!child.material) {
        child.material = defaultMat.clone();
      } else if (Array.isArray(child.material)) {
        child.material = child.material.map((m) => (m ? m : defaultMat.clone()));
      } else if (child.material instanceof THREE.MeshStandardMaterial) {
        child.material.side = THREE.DoubleSide;
      }
    }
  });

  const box = new THREE.Box3().setFromObject(root);
  const size = new THREE.Vector3();
  const center = new THREE.Vector3();
  box.getSize(size);
  box.getCenter(center);

  const rawDims: [number, number, number] = [
    Number(size.x.toFixed(2)),
    Number(size.y.toFixed(2)),
    Number(size.z.toFixed(2)),
  ];

  const maxDim = Math.max(size.x, size.y, size.z, 0.001);
  const scale = 2.2 / maxDim;

  root.scale.multiplyScalar(scale);
  root.position.set(
    -center.x * scale,
    -box.min.y * scale,
    -center.z * scale
  );

  return rawDims;
}

const ModelSceneContent: React.FC<{
  object: THREE.Object3D;
  wireframe: boolean;
  autoRotate: boolean;
}> = ({ object, wireframe, autoRotate }) => {
  const groupRef = useRef<THREE.Group | null>(null);

  useEffect(() => {
    object.traverse((child) => {
      if (child instanceof THREE.Mesh && child.material) {
        const mats = Array.isArray(child.material) ? child.material : [child.material];
        mats.forEach((m) => {
          if ("wireframe" in m) {
            (m as THREE.MeshStandardMaterial).wireframe = wireframe;
          }
        });
      }
    });
  }, [object, wireframe]);

  useFrame((_, delta) => {
    if (autoRotate && groupRef.current) {
      groupRef.current.rotation.y += delta * 0.45;
    }
  });

  return (
    <group ref={groupRef}>
      <primitive object={object} />
    </group>
  );
};

export const InlineModel3DViewer: React.FC<InlineModel3DViewerProps> = ({
  workspaceId,
  filePath,
  previewToken,
}) => {
  const [modelState, setModelState] = useState<ParsedModelState | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [wireframe, setWireframe] = useState(false);
  const [autoRotate, setAutoRotate] = useState(true);
  const [expanded, setExpanded] = useState(false);
  const [controlsKey, setControlsKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        const buf = await api.fetchWorkspaceAssetBuffer(workspaceId, filePath, previewToken);
        const lower = filePath.toLowerCase();
        let parsed: THREE.Object3D;

        if (lower.endsWith(".stl")) {
          const geo = new STLLoader().parse(buf);
          geo.computeVertexNormals();
          parsed = new THREE.Mesh(
            geo,
            new THREE.MeshStandardMaterial({
              color: "#38bdf8",
              metalness: 0.35,
              roughness: 0.38,
              side: THREE.DoubleSide,
            })
          );
        } else if (lower.endsWith(".glb") || lower.endsWith(".gltf")) {
          const gltf = await new GLTFLoader().parseAsync(buf, "");
          parsed = gltf.scene;
        } else {
          const text = new TextDecoder().decode(buf);
          parsed = new OBJLoader().parse(text);
        }

        const rawSize = normalizeAndStyleObject(parsed);
        if (!cancelled) {
          setModelState({ object: parsed, rawSize, buffer: buf });
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load 3D model");
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [workspaceId, filePath, previewToken]);

  const fileName = useMemo(() => filePath.split("/").pop() || filePath, [filePath]);

  const handleDownload = () => {
    if (!modelState) return;
    const blob = new Blob([modelState.buffer], { type: "application/octet-stream" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = fileName;
    a.click();
    URL.revokeObjectURL(url);
  };

  const renderCanvas = (heightClass: string) => (
    <div className={`relative w-full overflow-hidden bg-[#060b14] ${heightClass}`}>
      {loading && (
        <div className="flex h-full items-center justify-center gap-2 text-xs text-electric-300">
          <Loader2 className="h-4 w-4 animate-spin" />
          <span>Rendering interactive 3D model...</span>
        </div>
      )}
      {!loading && error && (
        <div className="flex h-full items-center justify-center px-4 text-center text-xs text-rose-300">
          3D Preview error: {error}
        </div>
      )}
      {!loading && !error && modelState && (
        <Canvas
          key={`${filePath}-${controlsKey}-${expanded ? "lg" : "sm"}`}
          camera={{ position: [3.2, 2.5, 3.4], fov: 42, near: 0.05, far: 200 }}
          gl={{ antialias: true, preserveDrawingBuffer: true }}
        >
          <color attach="background" args={["#060b14"]} />
          <ambientLight intensity={0.65} />
          <hemisphereLight args={["#e0f2fe", "#0f172a", 0.55]} />
          <directionalLight position={[5, 8, 6]} intensity={1.35} color="#ffffff" />
          <directionalLight position={[-5, 4, -5]} intensity={0.6} color="#38bdf8" />
          <pointLight position={[0, 4, -4]} intensity={0.5} color="#f59e0b" />

          <ModelSceneContent
            object={modelState.object}
            wireframe={wireframe}
            autoRotate={autoRotate}
          />

          <Grid
            args={[10, 10]}
            cellSize={0.5}
            cellThickness={0.5}
            cellColor="#1e293b"
            sectionSize={2}
            sectionThickness={1}
            sectionColor="#334155"
            fadeDistance={16}
            position={[0, -0.005, 0]}
          />
          <OrbitControls
            makeDefault
            enableDamping
            dampingFactor={0.08}
            target={[0, 0.85, 0]}
          />
        </Canvas>
      )}
      <div className="pointer-events-none absolute bottom-1.5 left-2.5 rounded bg-black/55 px-2 py-0.5 font-mono text-[10px] text-slate-400">
        Drag to rotate · Scroll to zoom · Right-click to pan
      </div>
    </div>
  );

  return (
    <>
      <div className="overflow-hidden rounded-xl border border-electric-500/35 bg-obsidian-950/90">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/90 px-3 py-2">
          <div className="flex min-w-0 items-center gap-2">
            <Box className="h-3.5 w-3.5 shrink-0 text-electric-400" />
            <span className="truncate font-mono text-[11px] font-medium text-slate-200">
              {fileName}
            </span>
            {modelState && (
              <span className="hidden rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[10px] text-slate-400 sm:inline">
                {modelState.rawSize[0]} × {modelState.rawSize[1]} × {modelState.rawSize[2]}
              </span>
            )}
          </div>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setAutoRotate((prev) => !prev)}
              title="Toggle Auto-Rotate"
              className={`rounded-md border px-2 py-1 text-[10px] transition ${
                autoRotate
                  ? "border-electric-500/50 bg-electric-500/15 text-electric-300"
                  : "border-slate-800 text-slate-400 hover:text-white"
              }`}
            >
              <RotateCw className="inline h-3 w-3 mr-1" />
              Spin
            </button>
            <button
              type="button"
              onClick={() => setWireframe((prev) => !prev)}
              title="Toggle Wireframe"
              className={`rounded-md border px-2 py-1 text-[10px] transition ${
                wireframe
                  ? "border-gold-500/50 bg-gold-500/15 text-gold-300"
                  : "border-slate-800 text-slate-400 hover:text-white"
              }`}
            >
              <Grid3X3 className="inline h-3 w-3 mr-1" />
              Wire
            </button>
            <button
              type="button"
              onClick={() => setControlsKey((k) => k + 1)}
              title="Reset Camera"
              className="rounded-md border border-slate-800 p-1 text-slate-400 hover:text-white"
            >
              <RotateCcw className="h-3 w-3" />
            </button>
            <button
              type="button"
              onClick={handleDownload}
              disabled={!modelState}
              title={`Download ${fileName}`}
              className="rounded-md border border-slate-800 p-1 text-slate-400 hover:text-white disabled:opacity-40"
            >
              <Download className="h-3 w-3" />
            </button>
            <button
              type="button"
              onClick={() => setExpanded(true)}
              title="Expand 3D View"
              className="rounded-md border border-slate-800 p-1 text-slate-400 hover:text-white"
            >
              <Maximize2 className="h-3 w-3" />
            </button>
          </div>
        </div>
        {renderCanvas("h-64 sm:h-72")}
      </div>

      {expanded && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4">
          <div className="flex h-[82vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-obsidian-950 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 px-4 py-2.5">
              <div className="flex items-center gap-2">
                <Box className="h-4 w-4 text-electric-400" />
                <span className="font-mono text-xs font-semibold text-white">{filePath}</span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleDownload}
                  disabled={!modelState}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-[11px] text-slate-200 hover:bg-slate-800"
                >
                  <Download className="h-3 w-3" />
                  Download
                </button>
                <button
                  type="button"
                  onClick={() => setExpanded(false)}
                  className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
                >
                  <Minimize2 className="h-4 w-4" />
                </button>
              </div>
            </div>
            <div className="flex-1">{renderCanvas("h-full")}</div>
          </div>
        </div>
      )}
    </>
  );
};

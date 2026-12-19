import React, { useMemo } from "react";
import * as THREE from "three";
import type { ThreeEvent } from "@react-three/fiber";
import type { CadPart } from "../types";

interface CadPartNodeProps {
  part: CadPart;
  allParts: CadPart[];
  selectedId: string | null;
  wireframe: boolean;
  explodeFactor: number;
  hiddenLayers: Set<string>;
  onSelect: (id: string) => void;
  onPointPick?: (point: [number, number, number]) => void;
  registerObjectRef?: (id: string, obj: THREE.Group | null) => void;
}

function num(val: unknown, fallback: number): number {
  const n = Number(val);
  return Number.isFinite(n) && n > 0 ? n : fallback;
}

const ComponentGeometry: React.FC<{
  part: CadPart;
  wireframe: boolean;
  isSelected: boolean;
}> = ({ part, wireframe, isSelected }) => {
  const p = part.params || {};
  const l = num(p.length, 60);
  const w = num(p.width, 40);
  const h = num(p.height, 20);
  const t = num(p.thickness, 3);
  const d = num(p.diameter, 20);
  const wall = Math.max(0.6, Math.min(num(p.wall_thickness, 2.2), Math.min(l, w, h) * 0.35));
  const bore = num(p.bore_diameter, d * 0.45);
  const teeth = Math.max(6, Math.min(Math.round(num(p.teeth, 18)), 64));
  const ventSlots = Math.max(3, Math.min(Math.round(num(p.vent_slots, 5)), 12));

  const gearGeo = useMemo(() => {
    if (part.component_type !== "gear") return null;
    const rPitch = Math.max(d, 4) / 2;
    const th = Math.min(rPitch * 0.22, 3);
    const rRoot = Math.max(rPitch - th * 0.5, 1);
    const rTip = rPitch + th * 0.5;
    const pts = teeth * 4;
    const shape = new THREE.Shape();
    for (let i = 0; i < pts; i++) {
      const ang = (Math.PI * 2 * i) / pts;
      const rad = i % 4 === 1 || i % 4 === 2 ? rTip : rRoot;
      const x = rad * Math.cos(ang);
      const y = rad * Math.sin(ang);
      if (i === 0) shape.moveTo(x, y);
      else shape.lineTo(x, y);
    }
    shape.closePath();
    const hole = new THREE.Path();
    hole.absarc(0, 0, Math.max(Math.min(bore / 2, rRoot - 0.5), 0.4), 0, Math.PI * 2, true);
    shape.holes.push(hole);
    const geo = new THREE.ExtrudeGeometry(shape, { depth: t, bevelEnabled: false });
    geo.rotateX(Math.PI / 2);
    geo.translate(0, t / 2, 0);
    return geo;
  }, [part.component_type, d, teeth, bore, t]);

  const matProps = {
    color: part.color || "#64748b",
    metalness: Number.isFinite(part.metalness) ? part.metalness : 0.25,
    roughness: Number.isFinite(part.roughness) ? part.roughness : 0.45,
    wireframe,
    emissive: isSelected ? "#0ea5e9" : "#000000",
    emissiveIntensity: isSelected ? 0.25 : 0,
  };

  switch (part.component_type) {
    case "enclosure": {
      const dx = Math.max(l / 2 - wall - 3.5, 2);
      const dz = Math.max(w / 2 - wall - 3.5, 2);
      const bossH = Math.max(h * 0.45, 3);
      return (
        <group>
          <mesh position={[0, -h / 2 + wall / 2, 0]} castShadow receiveShadow>
            <boxGeometry args={[l, wall, w]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh position={[0, wall / 2, -w / 2 + wall / 2]} castShadow receiveShadow>
            <boxGeometry args={[l, h - wall, wall]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh position={[0, wall / 2, w / 2 - wall / 2]} castShadow receiveShadow>
            <boxGeometry args={[l, h - wall, wall]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh position={[-l / 2 + wall / 2, wall / 2, 0]} castShadow receiveShadow>
            <boxGeometry args={[wall, h - wall, Math.max(w - 2 * wall, 1)]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh position={[l / 2 - wall / 2, wall / 2, 0]} castShadow receiveShadow>
            <boxGeometry args={[wall, h - wall, Math.max(w - 2 * wall, 1)]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          {Boolean(p.mounting_points ?? 4) &&
            [-dx, dx].flatMap((bx) =>
              [-dz, dz].map((bz) => (
                <mesh
                  key={`${bx}_${bz}`}
                  position={[bx, -h / 2 + wall + bossH / 2, bz]}
                  castShadow
                  receiveShadow
                >
                  <cylinderGeometry args={[2.5, 2.5, bossH, 16]} />
                  <meshStandardMaterial {...matProps} />
                </mesh>
              ))
            )}
        </group>
      );
    }

    case "screw":
    case "bolt": {
      const hr = Math.max(d / 2, 2);
      const hh = Math.max(t, hr * 0.7);
      const sr = Math.max(hr * 0.55, 1);
      const sh = Math.max(l, 6);
      const segs = part.component_type === "bolt" ? 6 : 20;
      return (
        <group>
          <mesh position={[0, sh / 2 + hh / 2, 0]} castShadow receiveShadow>
            <cylinderGeometry args={[hr, hr, hh, segs]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh castShadow receiveShadow>
            <cylinderGeometry args={[sr, sr, sh, 18]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
        </group>
      );
    }

    case "nut":
      return (
        <mesh castShadow receiveShadow>
          <cylinderGeometry args={[Math.max(d / 2, 2.5), Math.max(d / 2, 2.5), Math.max(t, 2), 6]} />
          <meshStandardMaterial {...matProps} />
        </mesh>
      );

    case "bearing": {
      const ro = Math.max(d / 2, 6);
      const ri = Math.max(Math.min(bore / 2, ro * 0.5), 1.5);
      return (
        <group>
          <mesh castShadow receiveShadow>
            <cylinderGeometry args={[ro, ro, Math.max(t, 4), 24]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh castShadow receiveShadow>
            <cylinderGeometry args={[ri * 1.4, ri * 1.4, Math.max(t, 4) + 0.3, 24]} />
            <meshStandardMaterial color="#d4af37" metalness={0.85} roughness={0.25} wireframe={wireframe} />
          </mesh>
        </group>
      );
    }

    case "gear":
      return gearGeo ? (
        <mesh geometry={gearGeo} castShadow receiveShadow>
          <meshStandardMaterial {...matProps} />
        </mesh>
      ) : null;

    case "shaft": {
      const r = Math.max(d / 2, 1.5);
      return (
        <group>
          <mesh castShadow receiveShadow>
            <cylinderGeometry args={[r, r, Math.max(l, 10), 24]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh position={[0, -l * 0.25, 0]} castShadow receiveShadow>
            <cylinderGeometry args={[r * 1.35, r * 1.35, Math.max(t, 3), 24]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
        </group>
      );
    }

    case "bracket":
      return (
        <group>
          <mesh position={[0, -h / 2 + t / 2, 0]} castShadow receiveShadow>
            <boxGeometry args={[l, t, w]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh position={[-l / 2 + t / 2, 0, 0]} castShadow receiveShadow>
            <boxGeometry args={[t, h, w]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
        </group>
      );

    case "hinge": {
      const leafW = Math.max(l * 0.45, 6);
      return (
        <group>
          <mesh position={[-leafW / 2 - d * 0.4, 0, 0]} castShadow receiveShadow>
            <boxGeometry args={[leafW, t, w]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh position={[leafW / 2 + d * 0.4, 0, 0]} castShadow receiveShadow>
            <boxGeometry args={[leafW, t, w]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh rotation={[Math.PI / 2, 0, 0]} castShadow receiveShadow>
            <cylinderGeometry args={[Math.max(d * 0.35, 2), Math.max(d * 0.35, 2), w, 16]} />
            <meshStandardMaterial color="#d4af37" metalness={0.85} roughness={0.25} wireframe={wireframe} />
          </mesh>
        </group>
      );
    }

    case "mounting_plate":
    case "pcb_board":
      return (
        <mesh castShadow receiveShadow>
          <boxGeometry args={[l, t, w]} />
          <meshStandardMaterial {...matProps} />
        </mesh>
      );

    case "button": {
      const r = Math.max(d / 2, 3);
      return (
        <group>
          <mesh position={[0, -h * 0.25, 0]} castShadow receiveShadow>
            <cylinderGeometry args={[r * 1.3, r * 1.3, Math.max(t * 0.5, 1.2), 20]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh position={[0, h * 0.15, 0]} castShadow receiveShadow>
            <cylinderGeometry args={[r, r, Math.max(h, 3), 20]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
        </group>
      );
    }

    case "connector":
      return (
        <group>
          <mesh castShadow receiveShadow>
            <boxGeometry args={[l, h, w]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh position={[0, 0, w * 0.35]} castShadow receiveShadow>
            <boxGeometry args={[l * 0.7, h * 0.3, w * 0.4]} />
            <meshStandardMaterial color="#d4af37" metalness={0.85} roughness={0.25} wireframe={wireframe} />
          </mesh>
        </group>
      );

    case "ventilation": {
      const slatW = Math.max(l / (ventSlots * 2), 1.2);
      return (
        <group>
          <mesh position={[0, 0, -w / 2 + 1]} castShadow receiveShadow>
            <boxGeometry args={[l, t, 2]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh position={[0, 0, w / 2 - 1]} castShadow receiveShadow>
            <boxGeometry args={[l, t, 2]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          {Array.from({ length: ventSlots }).map((_, idx) => {
            const x = -l / 2 + (idx + 0.5) * (l / ventSlots);
            return (
              <mesh key={idx} position={[x, 0, 0]} castShadow receiveShadow>
                <boxGeometry args={[slatW, t, Math.max(w - 4, 2)]} />
                <meshStandardMaterial {...matProps} />
              </mesh>
            );
          })}
        </group>
      );
    }

    case "battery_compartment":
      return (
        <group>
          <mesh position={[0, -h / 2 + wall / 2, 0]} castShadow receiveShadow>
            <boxGeometry args={[l, wall, w]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh position={[0, 0, -w / 2 + wall / 2]} castShadow receiveShadow>
            <boxGeometry args={[l, h, wall]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh position={[0, 0, w / 2 - wall / 2]} castShadow receiveShadow>
            <boxGeometry args={[l, h, wall]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
        </group>
      );

    case "sensor_mount": {
      const ro = Math.max(d / 2, 6);
      return (
        <group>
          <mesh castShadow receiveShadow>
            <cylinderGeometry args={[ro, ro, Math.max(h, 5), 24]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
          <mesh position={[0, -h / 2, 0]} castShadow receiveShadow>
            <boxGeometry args={[Math.max(l, ro * 2.6), Math.max(t, 2), Math.max(w, ro * 1.4)]} />
            <meshStandardMaterial {...matProps} />
          </mesh>
        </group>
      );
    }

    case "cylinder":
      return (
        <mesh castShadow receiveShadow>
          <cylinderGeometry args={[Math.max(d / 2, 2), Math.max(d / 2, 2), Math.max(h, 4), 24]} />
          <meshStandardMaterial {...matProps} />
        </mesh>
      );

    case "sphere":
      return (
        <mesh castShadow receiveShadow>
          <sphereGeometry args={[Math.max(d / 2, 3), 24, 18]} />
          <meshStandardMaterial {...matProps} />
        </mesh>
      );

    default:
      return (
        <mesh castShadow receiveShadow>
          <boxGeometry args={[l, h, w]} />
          <meshStandardMaterial {...matProps} />
        </mesh>
      );
  }
};

export const CadPartNode: React.FC<CadPartNodeProps> = ({
  part,
  allParts,
  selectedId,
  wireframe,
  explodeFactor,
  hiddenLayers,
  onSelect,
  onPointPick,
  registerObjectRef,
}) => {
  const layerHidden = hiddenLayers.has(part.layer);
  if (!part.visible || layerHidden) return null;

  const pos = part.transform?.position || [0, 0, 0];
  const rot = part.transform?.rotation || [0, 0, 0];
  const scl = part.transform?.scale || [1, 1, 1];

  let px = Number(pos[0]) || 0;
  let py = Number(pos[1]) || 0;
  let pz = Number(pos[2]) || 0;
  let rx = Number(rot[0]) || 0;
  let ry = Number(rot[1]) || 0;
  let rz = Number(rot[2]) || 0;

  const joint = part.joint || { type: "fixed", axis: "y", current_value: 0 };
  const jv = Number(joint.current_value) || 0;
  if (joint.type === "revolute") {
    if (joint.axis === "x") rx += jv;
    else if (joint.axis === "z") rz += jv;
    else ry += jv;
  } else if (joint.type === "slider") {
    if (joint.axis === "x") px += jv;
    else if (joint.axis === "z") pz += jv;
    else py += jv;
  }

  if (explodeFactor > 0 && part.parent_id) {
    py += explodeFactor * 24;
    px += explodeFactor * (px * 0.25);
    pz += explodeFactor * (pz * 0.25);
  }

  const deg2rad = Math.PI / 180;
  const children = allParts.filter((c) => c.parent_id === part.id);
  const isSelected = selectedId === part.id;

  const handleClick = (e: ThreeEvent<MouseEvent>) => {
    e.stopPropagation();
    if (onPointPick) {
      onPointPick([e.point.x, e.point.y, e.point.z]);
    } else {
      onSelect(part.id);
    }
  };

  return (
    <group
      ref={(el) => registerObjectRef?.(part.id, el)}
      position={[px, py, pz]}
      rotation={[rx * deg2rad, ry * deg2rad, rz * deg2rad]}
      scale={[Number(scl[0]) || 1, Number(scl[1]) || 1, Number(scl[2]) || 1]}
      onClick={handleClick}
    >
      <ComponentGeometry part={part} wireframe={wireframe} isSelected={isSelected} />
      {children.map((child) => (
        <CadPartNode
          key={child.id}
          part={child}
          allParts={allParts}
          selectedId={selectedId}
          wireframe={wireframe}
          explodeFactor={explodeFactor}
          hiddenLayers={hiddenLayers}
          onSelect={onSelect}
          onPointPick={onPointPick}
          registerObjectRef={registerObjectRef}
        />
      ))}
    </group>
  );
};

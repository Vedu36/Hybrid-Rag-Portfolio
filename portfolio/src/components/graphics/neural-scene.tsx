"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";
import { cn } from "@/lib/utils";

function fibonacciSphere(count: number, radius: number): THREE.Vector3[] {
  const points: THREE.Vector3[] = [];
  const offset = 2 / count;
  const increment = Math.PI * (3 - Math.sqrt(5));

  for (let index = 0; index < count; index += 1) {
    const y = index * offset - 1 + offset / 2;
    const r = Math.sqrt(Math.max(0, 1 - y * y));
    const phi = index * increment;
    const jitter = 0.9 + Math.random() * 0.2;

    points.push(
      new THREE.Vector3(
        Math.cos(phi) * r * radius * jitter,
        y * radius * jitter,
        Math.sin(phi) * r * radius * jitter,
      ),
    );
  }

  return points;
}

function createGlowTexture(): THREE.Texture {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 256;
  const context = canvas.getContext("2d");

  if (context) {
    const gradient = context.createRadialGradient(128, 128, 0, 128, 128, 128);
    gradient.addColorStop(0, "rgba(217, 255, 99, 0.5)");
    gradient.addColorStop(0.22, "rgba(217, 255, 99, 0.16)");
    gradient.addColorStop(0.55, "rgba(159, 180, 255, 0.05)");
    gradient.addColorStop(1, "rgba(0, 0, 0, 0)");
    context.fillStyle = gradient;
    context.fillRect(0, 0, 256, 256);
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

export function NeuralScene({ className }: { className?: string }) {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const reducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        alpha: true,
        antialias: true,
        powerPreference: "high-performance",
      });
    } catch {
      return;
    }

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100);
    camera.position.set(0, 0, 5.6);

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
    renderer.setClearColor(0x000000, 0);
    renderer.domElement.style.display = "block";
    renderer.domElement.style.width = "100%";
    renderer.domElement.style.height = "100%";
    container.appendChild(renderer.domElement);

    const group = new THREE.Group();
    group.rotation.x = -0.2;
    scene.add(group);

    const points = fibonacciSphere(230, 1.92);
    const positions = new Float32Array(points.length * 3);
    const colors = new Float32Array(points.length * 3);
    const lime = new THREE.Color("#d9ff63");
    const blue = new THREE.Color("#9fb4ff");

    points.forEach((point, index) => {
      positions[index * 3] = point.x;
      positions[index * 3 + 1] = point.y;
      positions[index * 3 + 2] = point.z;
      const mixed = lime.clone().lerp(blue, Math.random() * 0.62);
      colors[index * 3] = mixed.r;
      colors[index * 3 + 1] = mixed.g;
      colors[index * 3 + 2] = mixed.b;
    });

    const pointGeometry = new THREE.BufferGeometry();
    pointGeometry.setAttribute(
      "position",
      new THREE.BufferAttribute(positions, 3),
    );
    pointGeometry.setAttribute(
      "color",
      new THREE.BufferAttribute(colors, 3),
    );

    const pointMaterial = new THREE.PointsMaterial({
      size: 0.037,
      vertexColors: true,
      transparent: true,
      opacity: 0.92,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
    });
    group.add(new THREE.Points(pointGeometry, pointMaterial));

    const linePositions: number[] = [];
    const lineColors: number[] = [];
    const threshold = 0.61;

    for (let left = 0; left < points.length; left += 1) {
      for (let right = left + 1; right < points.length; right += 1) {
        if (points[left].distanceTo(points[right]) > threshold) continue;
        linePositions.push(
          points[left].x,
          points[left].y,
          points[left].z,
          points[right].x,
          points[right].y,
          points[right].z,
        );
        lineColors.push(
          lime.r * 0.7,
          lime.g * 0.7,
          lime.b * 0.7,
          blue.r * 0.7,
          blue.g * 0.7,
          blue.b * 0.7,
        );
      }
    }

    const lineGeometry = new THREE.BufferGeometry();
    lineGeometry.setAttribute(
      "position",
      new THREE.Float32BufferAttribute(linePositions, 3),
    );
    lineGeometry.setAttribute(
      "color",
      new THREE.Float32BufferAttribute(lineColors, 3),
    );
    const lineMaterial = new THREE.LineBasicMaterial({
      vertexColors: true,
      transparent: true,
      opacity: 0.13,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
    });
    group.add(new THREE.LineSegments(lineGeometry, lineMaterial));

    const coreGeometry = new THREE.IcosahedronGeometry(1.05, 1);
    const coreEdges = new THREE.EdgesGeometry(coreGeometry);
    const coreMaterial = new THREE.LineBasicMaterial({
      color: 0x9fb4ff,
      transparent: true,
      opacity: 0.18,
      depthWrite: false,
    });
    const core = new THREE.LineSegments(coreEdges, coreMaterial);
    group.add(core);

    const glowTexture = createGlowTexture();
    const glowMaterial = new THREE.SpriteMaterial({
      map: glowTexture,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      opacity: 0.95,
    });
    const glow = new THREE.Sprite(glowMaterial);
    glow.scale.set(6.5, 6.5, 1);
    glow.position.z = -0.8;
    scene.add(glow);

    const pointer = new THREE.Vector2();
    const targetRotation = new THREE.Vector2();
    let visible = true;
    let frame = 0;
    let disposed = false;

    const onPointerMove = (event: PointerEvent) => {
      const rect = container.getBoundingClientRect();
      pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -(((event.clientY - rect.top) / rect.height) * 2 - 1);
      targetRotation.set(pointer.y * 0.18, pointer.x * 0.28);
    };

    const resize = () => {
      const { width, height } = container.getBoundingClientRect();
      if (width === 0 || height === 0) return;
      renderer.setSize(width, height, false);
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
      renderer.render(scene, camera);
    };

    const resizeObserver = new ResizeObserver(resize);
    resizeObserver.observe(container);

    const intersectionObserver = new IntersectionObserver(
      ([entry]) => {
        visible = entry?.isIntersecting ?? true;
      },
      { rootMargin: "120px" },
    );
    intersectionObserver.observe(container);

    const onVisibilityChange = () => {
      visible = !document.hidden;
    };

    if (reducedMotion) {
      resize();
    } else {
      window.addEventListener("pointermove", onPointerMove, { passive: true });
      document.addEventListener("visibilitychange", onVisibilityChange);
      resize();

      const clock = new THREE.Clock();
      const animate = () => {
        if (disposed) return;
        frame = requestAnimationFrame(animate);
        if (!visible || document.hidden) return;

        const elapsed = clock.getElapsedTime();
        group.rotation.y = elapsed * 0.075 + targetRotation.y;
        group.rotation.x = -0.2 + Math.sin(elapsed * 0.18) * 0.04 + targetRotation.x;
        core.rotation.y = -elapsed * 0.16;
        core.rotation.z = elapsed * 0.05;
        glow.position.x = Math.sin(elapsed * 0.2) * 0.18;
        glow.position.y = Math.cos(elapsed * 0.17) * 0.12;

        renderer.render(scene, camera);
      };
      animate();
    }

    return () => {
      disposed = true;
      cancelAnimationFrame(frame);
      window.removeEventListener("pointermove", onPointerMove);
      document.removeEventListener("visibilitychange", onVisibilityChange);
      resizeObserver.disconnect();
      intersectionObserver.disconnect();
      renderer.dispose();
      pointGeometry.dispose();
      pointMaterial.dispose();
      lineGeometry.dispose();
      lineMaterial.dispose();
      coreGeometry.dispose();
      coreEdges.dispose();
      coreMaterial.dispose();
      glowTexture.dispose();
      glowMaterial.dispose();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, []);

  return (
    <div
      ref={containerRef}
      className={cn("pointer-events-none h-full w-full", className)}
      aria-hidden="true"
    />
  );
}

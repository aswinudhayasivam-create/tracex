import React, { useEffect, useRef } from "react";
import cytoscape from "cytoscape";

const TIER_COLORS = {
  monitor: "#22c55e",
  verify: "#f59e0b",
  escalate: "#f97316",
  hold: "#ef4444",
  unknown: "#64748b",
};

function formatINR(value) {
  const num = Math.round(Number(value) || 0);
  if (!Number.isFinite(num)) return "₹—";
  if (Math.abs(num) >= 1e11) return `₹${(num / 1e7).toLocaleString("en-IN")} crore`;
  return `₹${num.toLocaleString("en-IN")}`;
}

function buildElements(nodes = [], edges = []) {
  const nodeEls = nodes.map((n) => {
    const score = Math.round(Number(n.risk_score) || 0);
    const tier = TIER_COLORS[n.tier] ? n.tier : "unknown";
    const name = n.holder_name || n.account_id;
    return {
      group: "nodes",
      data: {
        id: n.account_id,
        label: `${name}\n(${score})`,
        tier,
        score,
        hop: Number(n.hop) || 0,
        amount: Number(n.tainted_amount) || 0,
      },
    };
  });

  const edgeEls = edges.map((e, idx) => {
    const tainted = Number(e.tainted_amount) || 0;
    const amount = Number(e.amount) || 0;
    return {
      group: "edges",
      data: {
        id: `e-${idx}-${e.source}-${e.target}`,
        source: e.source,
        target: e.target,
        amount,
        tainted,
        label: tainted > 20000 ? formatINR(tainted) : "",
      },
    };
  });

  return [...nodeEls, ...edgeEls];
}

export default function GraphView({ nodes = [], edges = [], selectedId, onSelect }) {
  const containerRef = useRef(null);
  const cyRef = useRef(null);
  const onSelectRef = useRef(onSelect);
  onSelectRef.current = onSelect;

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    if (!cyRef.current || cyRef.current.container() !== container) {
      if (cyRef.current) {
        cyRef.current.destroy();
      }
      const cy = cytoscape({
        container,
        elements: [],
        style: [
          {
            selector: "node",
            style: {
              "background-color": (ele) => TIER_COLORS[ele.data("tier")] || TIER_COLORS.unknown,
              width: (ele) => {
                const amt = ele.data("amount") || 0;
                const scaled = 34 + Math.min(36, Math.sqrt(Math.max(0, amt)) * 0.08);
                return Math.round(scaled);
              },
              height: (ele) => {
                const amt = ele.data("amount") || 0;
                const scaled = 34 + Math.min(36, Math.sqrt(Math.max(0, amt)) * 0.08);
                return Math.round(scaled);
              },
              label: "data(label)",
              color: "#ffffff",
              "font-size": 10,
              "font-weight": 600,
              "text-wrap": "wrap",
              "text-max-width": 110,
              "text-valign": "bottom",
              "text-margin-y": 8,
              "text-outline-color": "#0b1220",
              "text-outline-width": 2,
              "border-width": 2,
              "border-color": "#0b1220",
            },
          },
          {
            selector: "node:selected",
            style: {
              "border-width": 4,
              "border-color": "#38bdf8",
            },
          },
          {
            selector: "edge",
            style: {
              width: (ele) => {
                const amt = ele.data("amount") || 0;
                return Math.max(1.5, Math.min(6, 1.5 + Math.log10(Math.max(10, amt)) * 0.8));
              },
              "line-color": "#475569",
              "target-arrow-color": "#475569",
              "target-arrow-shape": "triangle",
              "curve-style": "bezier",
              label: "data(label)",
              color: "#e6edf7",
              "font-size": 9,
              "text-background-color": "#0b1220",
              "text-background-opacity": 0.85,
              "text-background-padding": 2,
            },
          },
        ],
        userZoomingEnabled: true,
        userPanningEnabled: true,
        boxSelectionEnabled: false,
      });

      cy.on("tap", "node", (evt) => {
        const id = evt.target.id();
        if (onSelectRef.current) onSelectRef.current(id);
      });

      cy.on("tap", (evt) => {
        if (evt.target === cy && onSelectRef.current) {
          onSelectRef.current(null);
        }
      });

      cyRef.current = cy;
    }

    const cy = cyRef.current;
    const elements = buildElements(nodes, edges);

    cy.batch(() => {
      cy.elements().remove();
      cy.add(elements);
    });

    const victim = nodes.find((n) => Number(n.hop) === 0) || nodes[0];
    if (nodes.length > 0) {
      cy.layout({
        name: "breadthfirst",
        roots: victim ? `#${CSS.escape(victim.account_id)}` : undefined,
        directed: true,
        spacingFactor: 1.35,
        animate: false,
        padding: 28,
      }).run();
      cy.fit(undefined, 28);
    }
  }, [nodes, edges]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.batch(() => {
      cy.nodes().unselect();
      if (selectedId) {
        const target = cy.getElementById(selectedId);
        if (target && target.length > 0) target.select();
      }
    });
  }, [selectedId, nodes]);

  useEffect(() => {
    const el = containerRef.current;
    const cy = cyRef.current;
    if (!el || !cy) return;
    const fit = () => {
      cy.resize();
      const narrow = el.clientWidth < 640;
      // On a phone the rupee labels sit on top of the account names, so the edges
      // keep their arrows and lose their text, and the node labels shrink a step.
      cy.edges().style({ "text-opacity": narrow ? 0 : 1 });
      // A phone was rendering these labels at roughly six pixels, which nobody can read.
      cy.nodes().style({ "font-size": narrow ? 10 : 10 });
      cy.fit(undefined, narrow ? 16 : 24);
    };
    fit();
    let ro = null;
    if (typeof ResizeObserver !== "undefined") {
      ro = new ResizeObserver(fit);
      ro.observe(el);
    }
    window.addEventListener("orientationchange", fit);
    return () => {
      if (ro) ro.disconnect();
      window.removeEventListener("orientationchange", fit);
    };
  }, [nodes]);

  useEffect(() => {
    return () => {
      if (cyRef.current) {
        cyRef.current.destroy();
        cyRef.current = null;
      }
    };
  }, []);

  return (
    <div className="card flex min-w-0 flex-col overflow-hidden">
      <div className="mb-2 flex flex-col gap-0.5 sm:flex-row sm:items-center sm:justify-between sm:gap-3">
        <h2 className="text-sm font-semibold text-[#e6edf7]">Money Trail Graph</h2>
        <span className="text-xs text-[#8ba0bd]">
          Tap a node to inspect · tap background to clear
        </span>
      </div>
      <div
        ref={containerRef}
        className="h-[370px] w-full max-w-full overflow-hidden rounded-lg border border-[#1e2a3f] bg-[#0b1220]"
      />
      <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-[#8ba0bd]">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#22c55e]" />
          Monitor (low risk)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#f59e0b]" />
          Verify holder (moderate)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#f97316]" />
          Escalate to fraud cell (high)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#ef4444]" />
          Hold request (critical)
        </span>
      </div>
    </div>
  );
}

// Pure helpers behind the learning path graph: what to draw, where, and what a
// drop means. Nothing here renders or calls the server, so it is tested alone.
import dagre from "@dagrejs/dagre";

export const NODE_WIDTH = 210;
export const NODE_HEIGHT = 64;
const STRIP_GAP = 110;
const STRIP_COLUMNS = 5;
const COLUMN_STEP = NODE_WIDTH + 30;
const ROW_STEP = NODE_HEIGHT + 30;
const MARGIN = 20;
// Room left of the concepts for each tier's name, and how far a tier's band
// reaches above and below its row.
const TIER_GUTTER = 96;
const TIER_PAD = 18;
// Links that skip a tier run down lanes to the right of the bands, so they
// never pass through a tier they do not belong to. Their sideways runs stay in
// the gaps between tiers, clear of the cards and of the middle of the gap,
// where the links between neighbouring tiers turn.
const LANE_GAP = 22;
const RANK_SEP = 110;
const ROW_PITCH = NODE_HEIGHT + RANK_SEP;
// Runs into a tier keep clear of the arrowheads on the cards below them.
const EXIT_EDGE = 24;
const ENTRY_EDGE = 32;
const GAP_STEP = 8;
const ROOT = "__start__";
const LINE_COLORS = { plain: "#97a3b1", faded: "#97a3b1", needed: "#1d6a86", leads: "#2f7556" };

const rowTop = (level) => MARGIN + level * ROW_PITCH;

const byPosition = (steps) => [...steps].sort((a, b) => a.position - b.position);

// Links that shape the path, one per "learn first" entry on a step. A link a
// longer chain already implies (Matter -> Liquid beside Matter -> Solid -> Liquid)
// stays stored but is not drawn.
export function pathEdges(steps) {
  return linkEdges(steps).filter((edge) => !edge.redundant);
}

// The links a longer chain implies: drawn dashed only while one of their two
// concepts is selected.
export function impliedEdges(steps) {
  return linkEdges(steps).filter((edge) => edge.redundant);
}

function linkEdges(steps) {
  return steps.flatMap((step) =>
    (step.prerequisites || []).map((link) => ({
      linkId: link.link_id,
      from: link.concept_id,
      to: step.concept_id,
      redundant: Boolean(link.redundant),
    })),
  );
}

// Concepts in the prerequisite graph, and those no link touches yet.
export function splitLinked(steps) {
  const touched = new Set();
  for (const edge of pathEdges(steps)) {
    touched.add(edge.from);
    touched.add(edge.to);
  }
  const ordered = byPosition(steps);
  return {
    linked: ordered.filter((step) => touched.has(step.concept_id)),
    unlinked: ordered.filter((step) => !touched.has(step.concept_id)),
  };
}

// Selecting a concept shows what must come before it and what builds on it.
export function highlightRoles(steps, selectedId) {
  const roles = new Map();
  if (selectedId === null || selectedId === undefined) return roles;
  for (const edge of linkEdges(steps)) {
    if (edge.to === selectedId) roles.set(edge.from, "is-needed");
    if (edge.from === selectedId) roles.set(edge.to, "is-leads");
  }
  roles.set(selectedId, "is-selected");
  return roles;
}

// Each link that skips a tier gets its own lane. Shorter links take the inner
// lanes, and in every gap the outer lanes run nearest the cards, so no lane's
// sideways run crosses another lane. A nudge moves the sideways runs off those
// of another set of lanes in the same gaps.
export function routeLanes(edges, levelOf, xOf, laneStart, nudge = 0) {
  const long = edges
    .filter((edge) => levelOf.get(edge.to) - levelOf.get(edge.from) > 1)
    .map((edge) => ({ edge, from: levelOf.get(edge.from), to: levelOf.get(edge.to) }))
    .sort((a, b) => (a.to - a.from) - (b.to - b.from) || xOf(b.edge.from) - xOf(a.edge.from));

  const routes = new Map();
  const exits = new Map();
  const entries = new Map();
  long.forEach((line, lane) => {
    line.lane = lane;
    routes.set(line.edge.linkId, { laneX: laneStart + (lane + 1) * LANE_GAP });
    exits.set(line.from, [...(exits.get(line.from) || []), line]);
    entries.set(line.to - 1, [...(entries.get(line.to - 1) || []), line]);
  });

  const spread = (count, edge) => (count > 1 ? Math.min(GAP_STEP, (RANK_SEP / 2 - edge - 6) / (count - 1)) : 0);
  for (const [gap, lines] of exits) {
    const step = spread(lines.length, EXIT_EDGE);
    [...lines].sort((a, b) => b.lane - a.lane).forEach((line, rank) => {
      routes.get(line.edge.linkId).exitY = rowTop(gap) + NODE_HEIGHT + EXIT_EDGE + rank * step + nudge;
    });
  }
  for (const [gap, lines] of entries) {
    const step = spread(lines.length, ENTRY_EDGE);
    [...lines].sort((a, b) => b.lane - a.lane).forEach((line, rank) => {
      routes.get(line.edge.linkId).entryY = rowTop(gap + 1) - ENTRY_EDGE - rank * step - nudge;
    });
  }
  return routes;
}

// Plain lines stay light; selecting a concept colours its own links like the
// rings on the cards they join and fades the rest.
function lineTone(edge, selectedId, hasSelection) {
  if (!hasSelection) return "plain";
  if (edge.to === selectedId) return "needed";
  if (edge.from === selectedId) return "leads";
  return "faded";
}

export function buildGraph(steps, selectedId = null) {
  const { linked, unlinked } = splitLinked(steps);
  const edges = pathEdges(steps);
  const roles = highlightRoles(steps, selectedId);
  const hasSelection = selectedId !== null && selectedId !== undefined;
  const roleOf = (id) => roles.get(id) || (hasSelection ? "is-dimmed" : "");

  // dagre returns centres; React Flow positions are top-left corners.
  const positions = new Map();
  const tiers = [];
  const tierOf = new Map();
  let laneStart = 0;
  let bottom = 0;
  if (linked.length) {
    // A concept's tier is its level from the learning path: tier 1 needs
    // nothing, and every other tier sits right below its deepest prerequisite.
    // dagre only decides the left-to-right order; each link's minimum length
    // and a hidden root keep its rows equal to those levels.
    const levelOf = new Map(linked.map((step) => [step.concept_id, step.dag_depth ?? 0]));
    const graph = new dagre.graphlib.Graph();
    graph.setGraph({ rankdir: "TB", nodesep: 50, ranksep: RANK_SEP, marginx: MARGIN, marginy: MARGIN });
    graph.setDefaultEdgeLabel(() => ({}));
    for (const step of linked) graph.setNode(String(step.concept_id), { width: NODE_WIDTH, height: NODE_HEIGHT });
    graph.setNode(ROOT, { width: 0, height: 0 });
    for (const step of linked) {
      if (levelOf.get(step.concept_id) === 0) graph.setEdge(ROOT, String(step.concept_id), { minlen: 1 });
    }
    for (const edge of edges) {
      const minlen = Math.max(1, levelOf.get(edge.to) - levelOf.get(edge.from));
      graph.setEdge(String(edge.from), String(edge.to), { minlen });
    }
    dagre.layout(graph);
    for (const step of linked) {
      const level = levelOf.get(step.concept_id);
      const y = rowTop(level);
      positions.set(step.concept_id, { x: TIER_GUTTER + graph.node(String(step.concept_id)).x - NODE_WIDTH / 2, y });
      tierOf.set(step.concept_id, level + 1);
      bottom = Math.max(bottom, y + NODE_HEIGHT);
    }
    const width = TIER_GUTTER + graph.graph().width;
    laneStart = width;
    const levels = [...new Set(levelOf.values())].sort((a, b) => a - b);
    levels.forEach((level) => {
      tiers.push({
        id: `tier-${level + 1}`,
        type: "tier",
        position: { x: 0, y: rowTop(level) - TIER_PAD },
        data: { number: level + 1, width, height: NODE_HEIGHT + TIER_PAD * 2 },
        draggable: false,
        selectable: false,
        // Behind the concepts, and clicks pass through to the canvas so a
        // click on empty band still clears the selection.
        zIndex: -1,
        style: { pointerEvents: "none" },
      });
    });
  }

  const stripTop = linked.length ? bottom + STRIP_GAP : MARGIN + 34;
  unlinked.forEach((step, index) => {
    positions.set(step.concept_id, {
      x: MARGIN + (index % STRIP_COLUMNS) * COLUMN_STEP,
      y: stripTop + Math.floor(index / STRIP_COLUMNS) * ROW_STEP,
    });
  });

  const nodes = [...tiers, ...byPosition(steps).map((step) => ({
    id: String(step.concept_id),
    type: "concept",
    position: positions.get(step.concept_id),
    data: { step, role: roleOf(step.concept_id), pending: (step.suggestions || []).length },
  }))];
  const levelByConcept = new Map([...tierOf].map(([id, tier]) => [id, tier - 1]));
  const xOf = (id) => positions.get(id).x;
  const routes = routeLanes(edges, levelByConcept, xOf, laneStart);
  const skipping = routes.size;

  // Implied links take lanes outside the drawn ones, so selecting a concept
  // never moves a line already on screen; their sideways runs sit halfway
  // between the drawn ones.
  const implied = impliedEdges(steps).filter((edge) => levelByConcept.has(edge.from) && levelByConcept.has(edge.to));
  const shownImplied = hasSelection
    ? implied.filter((edge) => edge.from === selectedId || edge.to === selectedId)
    : [];
  const impliedRoutes = routeLanes(shownImplied, levelByConcept, xOf, laneStart + skipping * LANE_GAP, GAP_STEP / 2);
  const impliedPerConcept = new Map();
  for (const edge of implied) {
    for (const id of [edge.from, edge.to]) impliedPerConcept.set(id, (impliedPerConcept.get(id) || 0) + 1);
  }
  const spareLanes = Math.max(0, ...impliedPerConcept.values());

  if (skipping || spareLanes) {
    // The view fits itself to nodes, not lines; an invisible point at the
    // last lane keeps the lanes inside it.
    nodes.push({
      id: "lane-spacer",
      type: "spacer",
      position: { x: laneStart + (skipping + spareLanes + 1) * LANE_GAP, y: 0 },
      data: {},
      draggable: false,
      selectable: false,
      style: { pointerEvents: "none" },
    });
  }
  if (unlinked.length) {
    nodes.push({
      id: "not-linked-label",
      type: "label",
      position: { x: MARGIN, y: stripTop - 34 },
      data: { text: "Not linked yet" },
      draggable: false,
      selectable: false,
    });
  }

  return {
    nodes,
    edges: [...edges, ...shownImplied].map((edge) => {
      const tone = lineTone(edge, selectedId, hasSelection);
      const color = LINE_COLORS[tone];
      const strong = tone === "needed" || tone === "leads";
      const common = {
        id: `link-${edge.linkId}`,
        source: String(edge.from),
        target: String(edge.to),
        zIndex: strong ? 1 : 0,
        markerEnd: { type: "arrowclosed", width: 16, height: 16, color },
        style: {
          stroke: color,
          strokeWidth: strong ? 2.25 : 1.25,
          opacity: tone === "faded" ? 0.15 : 1,
          ...(edge.redundant ? { strokeDasharray: "6 5" } : {}),
        },
      };
      const route = edge.redundant ? impliedRoutes.get(edge.linkId) : routes.get(edge.linkId);
      if (route) {
        // Down out of the prerequisite into the gap below its tier, across to
        // its lane, down the lane, across the gap above the concept that needs
        // it, and down into that concept.
        return { ...common, type: "lane", sourceHandle: "lane-out", targetHandle: "lane-in", data: route };
      }
      // Right-angle lines run down the gaps between tiers instead of cutting
      // diagonally across the concepts in between.
      return { ...common, type: "smoothstep", pathOptions: { borderRadius: 10 } };
    }),
  };
}

// How many concepts carry recommendations the teacher still has to decide.
export function conceptsToReview(steps) {
  return steps.filter((step) => (step.suggestions || []).length > 0).length;
}

// Dropping B (dragged) onto A (target) means "teach A before B".
export function classifyDrop(steps, draggedId, targetId) {
  if (draggedId === targetId) return { kind: "self", current: [] };
  const dragged = steps.find((step) => step.concept_id === draggedId);
  const current = dragged?.prerequisites || [];
  if (current.some((entry) => entry.concept_id === targetId)) return { kind: "already", current };
  if (!current.length) return { kind: "add", current };
  return { kind: "choose", current };
}

// The path as students follow it: one concept per row, top to bottom, drawn as
// a tree. Each concept hangs under its deepest prerequisite, the one that sets
// its level; every link is in the graph above. Lines run in their own lanes left
// of the cards, so none passes behind a card.
import { BaseEdge, Handle, Position, ReactFlow, ReactFlowProvider } from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import "./pathGraph.css";

const ROW = 90;
const INDENT = 60;
const LANE_GAP = 16;
const LINE_COLOR = "#6b7a8c";

function StepNode({ data }) {
  const title = data.step.title || "Untitled concept";
  return (
    <div className="pg-node" title={title}>
      <Handle type="target" position={Position.Left} isConnectable={false} style={{ top: "35%" }} />
      <span className="pg-node-position">{data.step.position}</span>
      <span className="pg-node-title">{title}</span>
      <Handle type="source" position={Position.Left} isConnectable={false} style={{ top: "70%" }} />
    </div>
  );
}

function TreeEdge({ id, sourceX, sourceY, targetX, targetY, data, markerEnd, style }) {
  const path = `M ${sourceX} ${sourceY} H ${data.laneX} V ${targetY} H ${targetX}`;
  return <BaseEdge id={id} path={path} markerEnd={markerEnd} style={style} />;
}

function assignLanes(lines) {
  const laneEnds = [];
  for (const line of lines) {
    let lane = laneEnds.findIndex((end) => end < line.fromRow);
    if (lane === -1) {
      lane = laneEnds.length;
      laneEnds.push(0);
    }
    laneEnds[lane] = line.toRow;
    line.lane = lane;
  }
  return laneEnds.length;
}

const NODE_TYPES = { step: StepNode };
const EDGE_TYPES = { tree: TreeEdge };

function treeParent(step, byId) {
  let parent = null;
  for (const link of step.prerequisites || []) {
    const candidate = byId.get(link.concept_id);
    if (!candidate) continue;
    if (!parent || candidate.dag_depth > parent.dag_depth
      || (candidate.dag_depth === parent.dag_depth && candidate.position > parent.position)) {
      parent = candidate;
    }
  }
  return parent;
}

export function buildOrderGraph(steps) {
  const ordered = [...steps].sort((a, b) => a.position - b.position);
  const byId = new Map(ordered.map((step) => [step.concept_id, step]));
  const rowOf = new Map(ordered.map((step, row) => [step.concept_id, row]));

  const lines = [];
  for (const step of ordered) {
    const parent = treeParent(step, byId);
    if (!parent) continue;
    lines.push({
      from: parent.concept_id,
      to: step.concept_id,
      fromRow: rowOf.get(parent.concept_id),
      toRow: rowOf.get(step.concept_id),
    });
  }
  lines.sort((a, b) => a.fromRow - b.fromRow || a.toRow - b.toRow);
  const laneCount = assignLanes(lines);
  const cardsLeft = (laneCount + 1) * LANE_GAP;

  const nodes = ordered.map((step, row) => ({
    id: String(step.concept_id),
    type: "step",
    position: { x: cardsLeft + (step.dag_depth ?? 0) * INDENT, y: row * ROW },
    data: { step },
    draggable: false,
  }));

  const edges = lines.map((line) => ({
    id: `tree-${line.from}-${line.to}`,
    source: String(line.from),
    target: String(line.to),
    type: "tree",
    data: { laneX: (laneCount - line.lane) * LANE_GAP },
    markerEnd: { type: "arrowclosed", width: 16, height: 16, color: LINE_COLOR },
    style: { stroke: LINE_COLOR, strokeWidth: 1.5 },
  }));

  return { nodes, edges };
}

export default function PathOrder({ steps }) {
  if (!steps.length) return null;
  const { nodes, edges } = buildOrderGraph(steps);

  return (
    <section className="path-order">
      <h4>Learning order</h4>
      <div className="pg-canvas path-order-canvas" style={{ height: steps.length * ROW + 60 }}>
        <ReactFlowProvider>
          <ReactFlow
            nodes={nodes}
            edges={edges}
            nodeTypes={NODE_TYPES}
            edgeTypes={EDGE_TYPES}
            nodesDraggable={false}
            nodesConnectable={false}
            elementsSelectable={false}
            zoomOnScroll={false}
            preventScrolling={false}
            fitView
            maxZoom={1}
          />
        </ReactFlowProvider>
      </div>
    </section>
  );
}

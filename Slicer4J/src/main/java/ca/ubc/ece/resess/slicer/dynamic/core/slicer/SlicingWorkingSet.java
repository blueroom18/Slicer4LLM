package ca.ubc.ece.resess.slicer.dynamic.core.slicer;

import java.util.ArrayDeque;
import java.util.Map;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.HashSet;
import java.util.ArrayList;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

import ca.ubc.ece.resess.slicer.dynamic.core.accesspath.AccessPath;
import ca.ubc.ece.resess.slicer.dynamic.core.statements.StatementInstance;
import ca.ubc.ece.resess.slicer.dynamic.core.utils.AnalysisLogger;
import ca.ubc.ece.resess.slicer.dynamic.core.utils.Constants;
import soot.toolkits.scalar.Pair;
import soot.Local;
import soot.Unit;
import soot.Value;
import soot.ValueBox;
import soot.jimple.AssignStmt;
import soot.jimple.FieldRef;
import soot.jimple.Stmt;

public class SlicingWorkingSet extends ArrayDeque<Pair<StatementInstance, AccessPath>> {
    
    private static final long serialVersionUID = 1L;
    private boolean stopSlicing;

    private long timeLastTrimmed = System.currentTimeMillis();

    DynamicSlice dynamicSlice = new DynamicSlice();
    private static final int NO_DEPTH_LIMIT = -1;
    private final Map<String, Integer> visited = new ConcurrentHashMap<>();
    private volatile int maxCrossMethodDepth = NO_DEPTH_LIMIT;

    public SlicingWorkingSet(boolean stopSlicing){
        this.stopSlicing = stopSlicing;
    }

    public void setMaxCrossMethodDepth(Integer depthLimit) {
        if (depthLimit == null || depthLimit < 0) {
            this.maxCrossMethodDepth = NO_DEPTH_LIMIT;
        } else {
            this.maxCrossMethodDepth = depthLimit;
        }
    }

    public int getMaxCrossMethodDepth() {
        return maxCrossMethodDepth;
    }

    public DynamicSlice
    getDynamicSlice() {
        return dynamicSlice;
    }

    public void setStopSlicing(boolean stopSlicing) {
        this.stopSlicing = stopSlicing;
    }

    public void addMultiple(StatementInstance iu, Set<AccessPath> variables, String edgeType){
        for (AccessPath var: variables) {
            Pair<StatementInstance, AccessPath> frontier = new Pair<>(iu, var);
            this.add(iu, var, frontier, edgeType);
        }
    }

    public synchronized void add(StatementInstance iu, AccessPath var, Pair<StatementInstance, AccessPath> source, String edgeType){
        Pair<StatementInstance, AccessPath> frontier = new Pair<>(iu, var);
        String frontierLine = keyFor(iu, var);
        int nextDepth = computeNextDepth(iu, source);

        if (isDepthLimited(nextDepth)) {
            AnalysisLogger.log(Constants.DEBUG, "Skip frontier {} due to depth {} > {}", frontier, nextDepth, maxCrossMethodDepth);
            return;
        }

        if (!this.stopSlicing) {
            if (!isVisited(frontierLine)) {
                AnalysisLogger.log(Constants.DEBUG, "Added to working set: {}", frontier);
                this.add(frontier);
                visited.put(frontierLine, nextDepth);
            }
        }
        
        if (!this.dynamicSlice.hasEdge(frontier.getO1().getLineNo(), source.getO1().getLineNo(), edgeType)) {
            dynamicSlice.add(frontier, source, edgeType);

            // if (((System.currentTimeMillis() - timeLastTrimmed) > 100000)) {
            //     AnalysisLogger.log(true, "Working set has: {}", this);
            // }
            // if (((System.currentTimeMillis() - timeLastTrimmed) > 10000) && this.size() > 100) {
            //     AnalysisLogger.log(true, "Working set size: {}", this.size());
            //     trim();
            //     timeLastTrimmed = System.currentTimeMillis();
            // }
        }
    }

    private void trim() {
        Set<String> seenStatements = new HashSet<>();
        Pair<StatementInstance, AccessPath> [] workingSetArray = this.toArray(new Pair [0]);
        int removedCount = 0;
        for (int i = workingSetArray.length - 1; i >= 0; i--) {
            StatementInstance stmt = workingSetArray[i].getO1();
            String stmtString = stmt.getUnit().toString() + stmt.getMethod().toString();
            if (seenStatements.contains(stmtString)) {
                this.remove(workingSetArray[i]);
                removedCount++;
            } else {
                seenStatements.add(stmtString);
            }
        }
        AnalysisLogger.log(true, "Removed {} elements from working set", removedCount);
    }

    private boolean isVisited(String pos) {
        return visited.containsKey(pos);
    }

    public boolean isVisited(StatementInstance iu, AccessPath var) {
        String frontierLine = keyFor(iu, var);
        return visited.containsKey(frontierLine);
    }

    public void addStmtOnly (StatementInstance si, Pair<StatementInstance, AccessPath> source, String edgeType){
        this.add(si, new AccessPath(si.getLineNo(), AccessPath.NOT_DEFINED, si), source, edgeType);
    }

    public synchronized void addMethodOfStmt(StatementInstance si, Pair<StatementInstance, AccessPath> source) {
        dynamicSlice.addMethod(source.getO1().getLineNo(), si.getLineNo());
    }

    public void addStmt(StatementInstance si, Pair<StatementInstance, AccessPath> source, String edgeType){
        Unit u = si.getUnit();
        List<ValueBox> useBoxes = u.getUseBoxes();
        AccessPath var = new AccessPath(si.getLineNo(), AccessPath.NOT_DEFINED, si);
        if (u instanceof AssignStmt) {
            AssignStmt stmt = (AssignStmt) u;
            Value r = stmt.getRightOp();
            if (r instanceof FieldRef) {
                if (((FieldRef) r).getUseBoxes().size() == 0) {
                    var = new AccessPath(((FieldRef) r).getField().getDeclaringClass().getName(), ((FieldRef) r).getField().getType(), si.getLineNo(), AccessPath.NOT_DEFINED, si);
                    var.setStaticField();
                } else {
                    for (ValueBox v: ((FieldRef) r).getUseBoxes()){
                        var = new AccessPath(v.getValue().toString(), v.getValue().getType(), si.getLineNo(), AccessPath.NOT_DEFINED, si);
                    }
                }
                var.add(((FieldRef) r).getField().getName(), ((FieldRef) r).getField().getType(), si);
                this.add(si, var, source, edgeType);
            } else {
                if (((Stmt) u).containsInvokeExpr()) {
                    for(ValueBox vb:useBoxes) {
                        if(vb.getValue() instanceof Local) {
                            var = new AccessPath(vb.getValue().toString(), vb.getValue().getType(), si.getLineNo(), AccessPath.NOT_DEFINED, si);
                            this.add(si, var, source, edgeType);
                        }
                    }
                } else {
                    if (r instanceof Local) {
                        var = new AccessPath(r.toString(), r.getType(), si.getLineNo(), AccessPath.NOT_DEFINED, si);
                        this.add(si, var, source, edgeType);
                    } else {
                        for(ValueBox vb:r.getUseBoxes()) {
                            if(vb.getValue() instanceof Local) {
                                var = new AccessPath(vb.getValue().toString(), vb.getValue().getType(), si.getLineNo(), AccessPath.NOT_DEFINED, si);
                                this.add(si, var, source, edgeType);
                            }
                        }
                    }
                }
            }
        } else {
            for(ValueBox vb:useBoxes) {
                if(vb.getValue() instanceof Local) {
                    var = new AccessPath(vb.getValue().toString(), vb.getValue().getType(), si.getLineNo(), AccessPath.NOT_DEFINED, si);
                    this.add(si, var, source, edgeType);
                }
            }
        }

        if (var.isEmpty()) {
            this.add(si, var, source, edgeType);
        }
    }

    public void removeAllWithStmt(StatementInstance dom) {
        Set<Pair<StatementInstance, AccessPath>> toRemove = new LinkedHashSet<>();
        for (Pair<StatementInstance, AccessPath> p : this) {
            if (p.getO1().equals(dom)) {
                toRemove.add(p);
            }
        }
        this.removeAll(toRemove);
    }

    private String keyFor(StatementInstance stmt, AccessPath var) {
        int line = stmt == null ? -1 : stmt.getLineNo();
        String path = (var == null || var.getPathString() == null) ? "" : var.getPathString();
        return line + ":" + path;
    }

    private int computeNextDepth(StatementInstance candidate, Pair<StatementInstance, AccessPath> source) {
        if (source == null) {
            return 0;
        }
        Integer parentDepth = visited.get(keyFor(source.getO1(), source.getO2()));
        int depth = parentDepth == null ? 0 : parentDepth;
        if (candidate == null) {
            return depth;
        }
        StatementInstance parentStmt = source.getO1();
        if (parentStmt == null || parentStmt.getMethod() == null || candidate.getMethod() == null) {
            return depth;
        }
        if (!parentStmt.getMethod().equals(candidate.getMethod())) {
            return depth + 1;
        }
        return depth;
    }

    private boolean isDepthLimited(int depth) {
        return maxCrossMethodDepth != NO_DEPTH_LIMIT && depth > maxCrossMethodDepth;
    }
}
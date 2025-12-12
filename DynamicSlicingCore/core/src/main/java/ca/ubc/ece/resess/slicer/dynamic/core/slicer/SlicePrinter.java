package ca.ubc.ece.resess.slicer.dynamic.core.slicer;

import java.io.File;
import java.io.IOException;
import java.nio.charset.Charset;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

import org.jgrapht.Graphs;

import org.apache.commons.io.FileUtils;

import soot.Unit;
import ca.ubc.ece.resess.slicer.dynamic.core.accesspath.AccessPath;
import ca.ubc.ece.resess.slicer.dynamic.core.graph.DynamicControlFlowGraph;
import ca.ubc.ece.resess.slicer.dynamic.core.graph.Edge;
import ca.ubc.ece.resess.slicer.dynamic.core.graph.EdgeType;
import ca.ubc.ece.resess.slicer.dynamic.core.statements.StatementInstance;
import ca.ubc.ece.resess.slicer.dynamic.core.utils.AnalysisLogger;
import soot.toolkits.scalar.Pair;

import org.jgrapht.graph.DefaultWeightedEdge;
import org.jgrapht.graph.SimpleDirectedWeightedGraph;

import guru.nidi.graphviz.attribute.Attributes;
import guru.nidi.graphviz.attribute.Font;
import guru.nidi.graphviz.attribute.ForNodeLink;
import guru.nidi.graphviz.attribute.Label;
import guru.nidi.graphviz.attribute.LinkAttr;
import guru.nidi.graphviz.attribute.Style;
import guru.nidi.graphviz.engine.Format;
import guru.nidi.graphviz.engine.Graphviz;
import guru.nidi.graphviz.engine.GraphvizException;
import guru.nidi.graphviz.engine.Rasterizer;
import guru.nidi.graphviz.model.Graph;
import guru.nidi.graphviz.model.LinkSource;
import guru.nidi.graphviz.model.MutableGraph;
import guru.nidi.graphviz.model.Node;
import static guru.nidi.graphviz.model.Factory.*;

public class SlicePrinter {

    private SlicePrinter() {
        throw new IllegalStateException("Utility class");
    }

    public static void printSliceLines(String outDir, DynamicSlice dynamicSlice) {
        String fileName = outDir + File.separator + "slice.log";
        Set<String> printList = new LinkedHashSet<>();
        for(Pair<Pair<StatementInstance, AccessPath>, Pair<StatementInstance, AccessPath>> entry: dynamicSlice) {
            StatementInstance sliceNode = entry.getO1().getO1();
            printList.add(sliceNode.getJavaSourceFile() + ":" + sliceNode.getJavaSourceLineNo());
        }
        try {
            FileUtils.writeLines(new File(fileName), printList);
        } catch (IOException e) {
            AnalysisLogger.warn(true, "Exception when writing slice: {}", e);
        }
    }

    public static void printDotGraph(String outDir, DynamicSlice dynamicSlice) {
        MutableGraph g = mutGraph("Dynamic Slice").setDirected(true);
        // Map<SootMethod, List<Node>> clusters = new LinkedHashMap<>();
        for(Pair<Pair<StatementInstance, AccessPath>, Pair<StatementInstance, AccessPath>> entry: dynamicSlice) {
            String edge = dynamicSlice.getEdges(entry.getO1().getO1().getLineNo(), entry.getO2().getO1().getLineNo());
            StatementInstance sliceNode = entry.getO1().getO1();
            AccessPath sliceEdge = entry.getO2().getO2();
            StatementInstance sourceNode = entry.getO2().getO1();
            Style<ForNodeLink> edgeStyle = Style.SOLID;
            if (edge.equals("control")) {
                edgeStyle = Style.DASHED;
            }
            String sourceStr = sourceNode.getUnit().toString().replace("\\", "");
            if (sourceStr.contains("goto")) {
                sourceStr = sourceStr.split("goto")[0];
            }
            String destStr = sliceNode.getUnit().toString().replace("\\", "");
            if (destStr.contains("goto")) {
                destStr = destStr.split("goto")[0];
            }
            String edgeStr = "";
            if (edge.equals("data")) {
                edgeStr = "    " + sliceEdge.getPathString();
            }

            Node newNode = node(sourceNode.getJavaSourceFile() + ":" + String.valueOf(sourceNode.getJavaSourceLineNo()) + ": " + sourceStr);
            if (sourceNode.equals(sliceNode)) {
                g.add(newNode);
            } else {
                g.add(newNode.link(
                    to(node(String.valueOf(sliceNode.getJavaSourceFile() + ":" + sliceNode.getJavaSourceLineNo()) + ": " + destStr)).with(edgeStyle, Label.of(edgeStr))));
            }



            // List<Node> clusterNodes = new ArrayList<>();
            // if (clusters.containsKey(sourceNode.getMethod())) {
            //     clusterNodes = clusters.get(sourceNode.getMethod());
            // }
            // clusterNodes.add(newNode);
            // clusters.put(sourceNode.getMethod(), clusterNodes);
            // clusterNodes = new ArrayList<>();
            // if (clusters.containsKey(sliceNode.getMethod())) {
            //     clusterNodes = clusters.get(sliceNode.getMethod());
            // }
            // clusterNodes.add(newNode);
            // clusters.put(sliceNode.getMethod(), clusterNodes);
        }
        // for (Map.Entry<SootMethod, List<Node>> cluster: clusters.entrySet()) {
        //     MutableGraph subG = mutGraph(cluster.getKey().getSignature()).setCluster(true);
        //     for (Node n: cluster.getValue()) {
        //         subG.add(n);
        //     }
        //     g.add(subG);
        // }
        try {
            // Graphviz.fromGraph(g).render(Format.SVG).toFile(new File(outDir + File.separator + "slice-graph.svg"));
            Graphviz.fromGraph(g).rasterize(Rasterizer.builtIn("pdf")).toFile(new File(outDir + File.separator + "slice-graph.pdf"));
        } catch (IOException | GraphvizException e) {
            AnalysisLogger.warn(true, "Exception when writing slice graph file: {}", e.getMessage());
        }
    }

    public static void printFunctionCallGraph(String outDir, DynamicSlice dynamicSlice, DynamicControlFlowGraph icdg, Collection<Integer> entrySliceLines) {
        if (dynamicSlice == null || icdg == null) {
            AnalysisLogger.warn(true, "Cannot render call graph without slice or ICDG");
            return;
        }

        Set<Integer> relevantLines = collectSliceLines(dynamicSlice);
        if (relevantLines.isEmpty()) {
            writeEmptyCallGraphLog(outDir, "Slice is empty; no call graph to render.");
            return;
        }

        Set<String> entryNodeKeys = collectEntryNodeKeys(entrySliceLines, icdg);
        Map<String, CallGraphNode> nodes = new LinkedHashMap<>();
        Map<String, CallGraphEdge> edges = new LinkedHashMap<>();

        for (Map.Entry<Integer, List<Edge>> entry : icdg.getEdgeSet()) {
            int sourceLine = entry.getKey();
            if (!relevantLines.contains(sourceLine)) {
                continue;
            }
            StatementInstance sourceStmt = icdg.mapNoUnits(sourceLine);
            if (sourceStmt == null) {
                continue;
            }
            for (Edge graphEdge : entry.getValue()) {
                if (!EdgeType.CALL_EDGE.equals(graphEdge.getEdgeType())) {
                    continue;
                }
                int destLine = graphEdge.getDestination();
                if (!relevantLines.contains(destLine)) {
                    continue;
                }
                StatementInstance destStmt = icdg.mapNoUnits(destLine);
                if (destStmt == null) {
                    continue;
                }

                CallGraphNode srcNode = nodes.computeIfAbsent(CallGraphNode.createKey(sourceStmt), key -> CallGraphNode.from(sourceStmt, entryNodeKeys.contains(key)));
                CallGraphNode dstNode = nodes.computeIfAbsent(CallGraphNode.createKey(destStmt), key -> CallGraphNode.from(destStmt, entryNodeKeys.contains(key)));
                CallGraphEdge callEdge = edges.computeIfAbsent(CallGraphEdge.createKey(srcNode, dstNode), key -> new CallGraphEdge(srcNode, dstNode));
                callEdge.addCallSite(sourceStmt);
            }
        }

        if (edges.isEmpty()) {
            writeEmptyCallGraphLog(outDir, "Slice does not include CALL edges.");
            return;
        }

        writeCallGraphLog(outDir, edges.values());
        writeCallGraphPdf(outDir, edges.values());
    }

    private static Set<Integer> collectSliceLines(DynamicSlice dynamicSlice) {
        Set<Integer> lines = new HashSet<>();
        for (Pair<Pair<StatementInstance, AccessPath>, Pair<StatementInstance, AccessPath>> entry : dynamicSlice) {
            lines.add(entry.getO1().getO1().getLineNo());
            lines.add(entry.getO2().getO1().getLineNo());
        }
        return lines;
    }

    private static Set<String> collectEntryNodeKeys(Collection<Integer> entrySliceLines, DynamicControlFlowGraph icdg) {
        Set<String> entryKeys = new HashSet<>();
        if (entrySliceLines == null) {
            return entryKeys;
        }
        for (Integer line : entrySliceLines) {
            if (line == null) {
                continue;
            }
            StatementInstance stmt = icdg.mapNoUnits(line);
            if (stmt == null) {
                continue;
            }
            entryKeys.add(CallGraphNode.createKey(stmt));
        }
        return entryKeys;
    }

    private static void writeEmptyCallGraphLog(String outDir, String reason) {
        List<String> logLines = new ArrayList<>();
        logLines.add("Function Call Graph:");
        logLines.add("---------------------");
        logLines.add(reason);
        try {
            FileUtils.writeLines(new File(outDir + File.separator + "slice-function.log"), Charset.defaultCharset().name(), logLines);
        } catch (IOException e) {
            AnalysisLogger.warn(true, "Exception when writing empty call graph log: {}", e.getMessage());
        }
    }

    private static void writeCallGraphLog(String outDir, Collection<CallGraphEdge> edges) {
        List<String> logLines = new ArrayList<>();
        logLines.add("Function Call Graph:");
        logLines.add("---------------------");
        for (CallGraphEdge edge : edges) {
            logLines.add(edge.toLogString());
        }
        try {
            FileUtils.writeLines(new File(outDir + File.separator + "slice-function.log"), Charset.defaultCharset().name(), logLines);
        } catch (IOException e) {
            AnalysisLogger.warn(true, "Exception when writing call graph log: {}", e.getMessage());
        }
    }

    private static void writeCallGraphPdf(String outDir, Collection<CallGraphEdge> edges) {
        MutableGraph g = mutGraph("Function Call Graph").setDirected(true);
        Map<String, Node> renderedNodes = new HashMap<>();
        for (CallGraphEdge edge : edges) {
            Node src = renderedNodes.computeIfAbsent(edge.getSource().getNodeId(), key -> node(edge.getSource().getNodeId()).with(Label.of(edge.getSource().getGraphLabel())));
            Node dst = renderedNodes.computeIfAbsent(edge.getTarget().getNodeId(), key -> node(edge.getTarget().getNodeId()).with(Label.of(edge.getTarget().getGraphLabel())));
            if (edge.getEdgeLabel().isEmpty()) {
                g.add(src.link(to(dst)));
            } else {
                g.add(src.link(to(dst).with(Label.of(edge.getEdgeLabel()))));
            }
        }
        try {
            Graphviz.fromGraph(g).rasterize(Rasterizer.builtIn("pdf")).toFile(new File(outDir + File.separator + "slice-function.pdf"));
        } catch (IOException | GraphvizException e) {
            AnalysisLogger.warn(true, "Exception when writing call graph pdf: {}", e.getMessage());
        }
    }

    public static void printSliceWithDependencies(String outDir, DynamicSlice dynamicSlice, List<Integer> backwardSlicePositions) {
        Map<Integer, List<String>> toPrintMap = new HashMap<>();
        for(Pair<Pair<StatementInstance, AccessPath>, Pair<StatementInstance, AccessPath>> entry: dynamicSlice) {
            String edge = dynamicSlice.getEdges(entry.getO1().getO1().getLineNo(), entry.getO2().getO1().getLineNo());
            StatementInstance sliceNode = entry.getO1().getO1();
            AccessPath sliceEdge = entry.getO2().getO2();
            StatementInstance sourceNode = entry.getO2().getO1();

            String sourceStr = sourceNode.getJavaSourceFile() + ":" + sourceNode.getJavaSourceLineNo();
            
            String destStr = sliceNode.getUnit().toString().replace("\\", "");
            if (destStr.contains("goto")) {
                destStr = destStr.split("goto")[0];
            }
            String destSource = sliceNode.getJavaSourceFile() + ":" + sliceNode.getJavaSourceLineNo();
            destStr = "(" + destSource + ")  " + destStr;
            String edgeStr = "";
            if (edge.equals("data")) {
                edgeStr = ":" + sliceEdge.getPathString();
            }

            StringBuilder sb = new StringBuilder();
            sb.append(destStr);
            sb.append(" <--");
            sb.append(edge);
            sb.append(edgeStr);
            sb.append("-- ");
            sb.append(sourceStr);
            String newLine = sb.toString();
            
            
            int key = sliceNode.getLineNo();
            if ((sliceNode.getLineNo() == sourceNode.getLineNo()) && backwardSlicePositions.contains(sliceNode.getLineNo()) && backwardSlicePositions.contains(sourceNode.getLineNo())) {
                key = Integer.MAX_VALUE-1;
            }
            List<String> linesAtNode = toPrintMap.getOrDefault(key, new ArrayList<>());
            linesAtNode.add(newLine);
            toPrintMap.put(key, linesAtNode);
        }
        List<String> toPrint = new ArrayList<>();
        AnalysisLogger.log(true, "toPrintMap is {}", toPrintMap);
        toPrint.add("Slice:");
        toPrint.add("---------------------");

        
        for (Integer key : toPrintMap.keySet().stream().sorted().collect(Collectors.toList())) {
            for (String newLine : toPrintMap.get(key)) {
                if (!toPrint.contains(newLine)) {
                    toPrint.add(newLine);
                }
            }
        }

        String fileName = outDir + File.separator + "slice-dependencies.log";
        try {
            FileUtils.writeLines(new File(fileName), toPrint);
        } catch (IOException e) {
            AnalysisLogger.warn(true, "Exception when writing slice: {}", e);
        }
    }


    public static void printRawSlice(String outDir, DynamicSlice dynamicSlice) {
        List<String> staticPrint = new ArrayList<>();
        Set<String> staticSlice = new LinkedHashSet<>();
        
        for(Pair<Pair<StatementInstance, AccessPath>, Pair<StatementInstance, AccessPath>> entry: dynamicSlice) {
            Pair<StatementInstance, AccessPath> iup = entry.getO1();
            StatementInstance si = iup.getO1();
            String toPrint = si.getJavaSourceFile() + ":" + si.getJavaSourceLineNo() + "    " + si.getThreadID() + "    " + si.getLineNo() +":"+ si.getUnitString(); 
            if (!staticSlice.contains(toPrint)) {
                staticSlice.add(toPrint);
                staticPrint.add(toPrint);
            }
        }
        String fileName = outDir + File.separator + "raw-slice.log";
        try {
            FileUtils.writeLines(new File(fileName), staticPrint);
        } catch (IOException e) {
            AnalysisLogger.warn(true, "Exception when writing slice: {}", e);
        }
    }


    public static void printSlices(DynamicSlice dynamicSlice) {
        AnalysisLogger.log(true, "Printing dynamic slice:");
        for(Pair<Pair<StatementInstance, AccessPath>, Pair<StatementInstance, AccessPath>> entry: dynamicSlice) {
            Pair<StatementInstance, AccessPath> iup = entry.getO1();
            String toPrint = iup.toString() + "   from:" + entry.getO2();
            AnalysisLogger.log(true, "{}", toPrint);
        }
        AnalysisLogger.log(true, "Printing static slice:");
        for(Pair<Pair<StatementInstance, AccessPath>, Pair<StatementInstance, AccessPath>> entry: dynamicSlice) {
            Pair<StatementInstance, AccessPath> iup = entry.getO1();
            StatementInstance iu = iup.getO1();
            String toPrint = iu.getMethod().getSignature() + ":" + iu.getUnit().getJavaSourceStartLineNumber() + "-" + iu.getUnit().getJavaSourceStartColumnNumber() + ":" + iu.getUnit().toString();
            AnalysisLogger.log(true, "{}", toPrint + "   from:" + entry.getO2());
        }
    }

    public static void printSliceGraph(DynamicSlice dynamicSlice) {
        SimpleDirectedWeightedGraph<Integer, DefaultWeightedEdge> graph = dynamicSlice.getChopGraph();
        AnalysisLogger.log(true, "Graph:");
        for (Integer v: graph.vertexSet()) {
            List<Integer> nodes = Graphs.predecessorListOf(graph, v);
            for (Integer node: nodes) {
                AnalysisLogger.log(true, "{} --> {}", v, node);
            }
        }
        AnalysisLogger.log(true, "Graph End");
    }


    public static void printToCSV (String fileName, DynamicSlice dynamicSlice) {
        ArrayList<String> printList = new ArrayList<>();
        Set<String> lines = new LinkedHashSet<>();
        printList.add("ID, Method, Class, Line, Source, Var");
        for (Pair<Pair<StatementInstance, AccessPath>, Pair<StatementInstance, AccessPath>> elem : dynamicSlice) {
            StatementInstance iu = elem.getO1().getO1();
            //int id = dynamicSlice.getOrder(elem.getO1());
            int id = -1;
            String method = iu.getMethod().getSubSignature().replace(',', ';');
            String clString = iu.getMethod().getDeclaringClass().getName().replace(',', ';');
            String sourceLineNo = getSourceLineNumber(iu);
            String line = iu.getUnit().toString().replace(',', ';');
            line = method + ", " + clString + ", " + line;
            if (!lines.contains(line)) {
                lines.add(line);
                Pair<StatementInstance, AccessPath> source = elem.getO2();
                //int sourceId = dynamicSlice.getOrder(source);
                int sourceId = -1;
                String toPrint = String.valueOf(id) + ", " + line + ", " + sourceLineNo + ", " + sourceId + ", " + source.getO2().toString();
                printList.add(toPrint);
            }
        }
        try {
            AnalysisLogger.log(true, "Number of lines: {}", printList.size()-1);
            FileUtils.writeLines(new File(fileName), printList);
        } catch (IOException e) {
            AnalysisLogger.warn(true, "Exception when writing csv: {}", e);
        }
        
    }

    private static String getSourceLineNumber(StatementInstance iu) {
        int lineNo = iu.getUnit().getJavaSourceStartLineNumber();
        if (lineNo == -1) {
            int counter = 0;
            for (Unit u: iu.getMethod().getActiveBody().getUnits()) {
                counter++;
                if (u.equals(iu.getUnit())) {
                    lineNo = counter;
                }
            }
        }
        return String.valueOf(lineNo);
    }

    private static String formatLocation(StatementInstance stmt) {
        String sourceFile = stmt.getJavaSourceFile();
        if (sourceFile == null) {
            sourceFile = "unknown";
        } else {
            sourceFile = new File(sourceFile).getName();
        }
        int line = stmt.getJavaSourceLineNo();
        if (line <= 0) {
            line = stmt.getLineNo();
        }
        return sourceFile + ":" + line;
    }

    private static String formatThreadId(Long threadId) {
        if (threadId == null) {
            return "T?";
        }
        return "T" + threadId;
    }

    private static final class CallGraphNode {
        private final String key;
        private final String nodeId;
        private final String methodSignature;
        private final String location;
        private final String threadLabel;
        private final boolean entryPoint;

        private CallGraphNode(String key, StatementInstance stmt, boolean entryPoint) {
            this.key = key;
            this.nodeId = "cg_" + Integer.toHexString(key.hashCode());
            this.methodSignature = stmt.getMethod().getSignature();
            this.location = formatLocation(stmt);
            this.threadLabel = formatThreadId(stmt.getThreadID());
            this.entryPoint = entryPoint;
        }

        static CallGraphNode from(StatementInstance stmt, boolean entryPoint) {
            return new CallGraphNode(createKey(stmt), stmt, entryPoint);
        }

        static String createKey(StatementInstance stmt) {
            Long threadId = stmt.getThreadID();
            String tid = threadId == null ? "null" : threadId.toString();
            return tid + "|" + stmt.getMethod().getSignature();
        }

        String getNodeId() {
            return nodeId;
        }

        String getGraphLabel() {
            StringBuilder sb = new StringBuilder();
            sb.append(methodSignature).append("\n").append(location).append("\n[").append(threadLabel).append("]");
            if (entryPoint) {
                sb.append("\n<ENTRY>");
            }
            return sb.toString();
        }

        String getLogLabel() {
            StringBuilder sb = new StringBuilder();
            sb.append(methodSignature).append(" @ ").append(location).append(" [").append(threadLabel).append("]");
            if (entryPoint) {
                sb.append(" <ENTRY>");
            }
            return sb.toString();
        }

        String getKey() {
            return key;
        }
    }

    private static final class CallGraphEdge {
        private final CallGraphNode source;
        private final CallGraphNode target;
        private final LinkedHashSet<String> callSites = new LinkedHashSet<>();

        private CallGraphEdge(CallGraphNode source, CallGraphNode target) {
            this.source = source;
            this.target = target;
        }

        static String createKey(CallGraphNode source, CallGraphNode target) {
            return source.getKey() + "->" + target.getKey();
        }

        void addCallSite(StatementInstance stmt) {
            callSites.add(formatLocation(stmt));
        }

        String toLogString() {
            StringBuilder sb = new StringBuilder();
            sb.append(source.getLogLabel()).append(" --> ").append(target.getLogLabel());
            if (!callSites.isEmpty()) {
                sb.append(" | call-sites: ");
                sb.append(String.join(", ", callSites));
            }
            return sb.toString();
        }

        String getEdgeLabel() {
            if (callSites.isEmpty()) {
                return "";
            }
            return "call-sites: " + callSites.stream().collect(Collectors.joining("\n"));
        }

        CallGraphNode getSource() {
            return source;
        }

        CallGraphNode getTarget() {
            return target;
        }
    }
}

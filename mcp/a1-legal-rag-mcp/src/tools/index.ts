import type { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import type { ToolContext } from "./search.js";
import { registerSearchTool } from "./search.js";
import { registerAnswerTool } from "./answer.js";
import { registerGetActTool } from "./getAct.js";
import { registerCompareVersionsTool } from "./compareVersions.js";
import { registerExportChecklistTool } from "./exportChecklist.js";
import { registerListSourcesTool } from "./listSources.js";
import { registerRefreshSourceTool } from "./refreshSource.js";
import { registerValidateCitationsTool } from "./validateCitations.js";

/**
 * Registers all 8 legal-RAG tools on the given MCP server.
 */
export function registerAllTools(server: McpServer, ctx: ToolContext): void {
  registerSearchTool(server, ctx);
  registerAnswerTool(server, ctx);
  registerGetActTool(server, ctx);
  registerCompareVersionsTool(server, ctx);
  registerExportChecklistTool(server, ctx);
  registerListSourcesTool(server, ctx);
  registerRefreshSourceTool(server, ctx);
  registerValidateCitationsTool(server, ctx);
}

export type { ToolContext } from "./search.js";
// ShortVideo Google Flow Studio — AntiGem plugin worker. All logic lives in flow_mcp_router.js.
import { configureFlowStudio, flowExecute, mcpListener } from './flow_mcp_router.js';
configureFlowStudio({ pluginId: 'shortvideo-google-flow', version: '1.2.8' });
chrome.runtime.onMessage.addListener(mcpListener(flowExecute));

import { createContext, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

export type Lang = "zh" | "en";

const messages: Record<Lang, Record<string, string>> = {
  zh: {
    "nav.home": "首页",
    "nav.browse": "分类",
    "nav.graph": "图谱",
    "nav.cheatsheets": "速查表",
    "nav.settings": "设置",
    "nav.about": "关于",
    "nav.menu": "菜单",
    "home.hero": "想做什么？直接搜",
    "home.subtitle": "命令名、别名，或用一句话描述你的任务",
    "home.placeholder": "搜索命令名，或描述你想做的事…",
    "home.hint": "按 / 聚焦搜索",
    "home.results": "搜索结果",
    "home.categories": "分类入口",
    "home.cheatsheets": "场景速查",
    "common.copy": "复制",
    "common.copied": "已复制",
    "common.loading": "加载中…",
    "common.empty": "没有结果",
    "detail.usage": "用法",
    "detail.examples": "示例",
    "detail.parameters": "参数",
    "detail.summary": "说明",
    "detail.relations": "关系",
    "detail.sourceStructure": "源码结构",
    "detail.primaryFunctions": "主要函数",
    "detail.secondaryFunctions": "次要函数",
    "detail.callChain": "调用链",
    "detail.source": "来源",
    "detail.local": "本机信息",
    "detail.refresh": "刷新本机信息",
    "detail.openGraph": "在图谱中查看",
    "detail.quick": "速查",
    "detail.full": "完整参考",
    "detail.pipelines": "管线推荐",
    "detail.keyboardHint": "按 Esc 返回首页",
    "relations.similar": "相似",
    "relations.complementary": "管线搭配",
    "relations.alternative": "替代实现",
    "relations.predefined": "预定义",
    "relations.belongs_to": "所属分类",
    "relations.implemented_in": "实现",
    "relations.path": "路径",
    "graph.title": "图谱探索",
    "graph.mode": "模式",
    "graph.mode.neighborhood": "邻域浏览",
    "graph.mode.path": "路径发现",
    "graph.mode.clusters": "聚类总览",
    "graph.clusterBy": "聚类维度",
    "graph.by.category": "按分类",
    "graph.by.family": "按实现族",
    "graph.legend": "图例",
    "graph.start": "起点命令",
    "graph.target": "目标命令",
    "graph.depth": "深度",
    "graph.edgeTypes": "关系类型",
    "graph.query": "查询",
    "graph.findPath": "查找路径",
    "graph.openDetail": "打开详情",
    "browse.title": "分类浏览",
    "browse.count": "个命令",
    "cheatsheets.title": "场景速查",
    "cheatsheet.logs.title": "日志排查",
    "cheatsheet.logs.hint": "找错误、追日志、统计频率",
    "cheatsheet.rename.title": "批量重命名",
    "cheatsheet.rename.hint": "按模式改名、批量替换",
    "cheatsheet.archives.title": "压缩解压",
    "cheatsheet.archives.hint": "tar、gzip、zip 常用组合",
    "cheatsheet.stats.title": "文本统计",
    "cheatsheet.stats.hint": "行数、词频、字段聚合",
    "settings.title": "设置",
    "settings.language": "语言",
    "settings.theme": "主题",
    "settings.theme.auto": "跟随系统",
    "settings.theme.light": "浅色",
    "settings.theme.dark": "深色",
    "settings.token": "API 令牌",
    "settings.tokenHint": "knowgraph serve 启动时打印的会话令牌",
    "settings.save": "保存",
    "settings.saved": "已保存",
    "settings.pack": "知识包",
    "settings.engine": "图引擎",
    "about.title": "关于",
    "about.body": "knowGraph 是一个搜索优先的 Linux 命令知识应用：离线知识包、快照存储与内嵌命令图谱。",
    "about.data": "数据来源",
    "about.license": "许可",
  },
  en: {
    "nav.home": "Home",
    "nav.browse": "Browse",
    "nav.graph": "Graph",
    "nav.cheatsheets": "Cheat sheets",
    "nav.settings": "Settings",
    "nav.about": "About",
    "nav.menu": "Menu",
    "home.hero": "What do you want to do?",
    "home.subtitle": "Search a command, an alias, or describe your task",
    "home.placeholder": "Search a command or describe your task…",
    "home.hint": "Press / to focus search",
    "home.results": "Results",
    "home.categories": "Categories",
    "home.cheatsheets": "Cheat sheets",
    "common.copy": "Copy",
    "common.copied": "Copied",
    "common.loading": "Loading…",
    "common.empty": "No results",
    "detail.usage": "Usage",
    "detail.examples": "Examples",
    "detail.parameters": "Options",
    "detail.summary": "About",
    "detail.relations": "Relations",
    "detail.sourceStructure": "Source structure",
    "detail.primaryFunctions": "Primary functions",
    "detail.secondaryFunctions": "Secondary functions",
    "detail.callChain": "Call chain",
    "detail.source": "Source",
    "detail.local": "Local data",
    "detail.refresh": "Refresh local data",
    "detail.openGraph": "Open in graph",
    "detail.quick": "Quick",
    "detail.full": "Full reference",
    "detail.pipelines": "Pipelines",
    "detail.keyboardHint": "Press Esc to go home",
    "relations.similar": "Similar",
    "relations.complementary": "Pipelines",
    "relations.alternative": "Alternatives",
    "relations.predefined": "Predefined",
    "relations.belongs_to": "Category",
    "relations.implemented_in": "Implementation",
    "relations.path": "Path",
    "graph.title": "Graph explorer",
    "graph.mode": "Mode",
    "graph.mode.neighborhood": "Neighborhood",
    "graph.mode.path": "Path finding",
    "graph.mode.clusters": "Clusters",
    "graph.clusterBy": "Cluster by",
    "graph.by.category": "Category",
    "graph.by.family": "Family",
    "graph.legend": "Legend",
    "graph.start": "Start command",
    "graph.target": "Target command",
    "graph.depth": "Depth",
    "graph.edgeTypes": "Edge types",
    "graph.query": "Query",
    "graph.findPath": "Find path",
    "graph.openDetail": "Open details",
    "browse.title": "Browse",
    "browse.count": "commands",
    "cheatsheets.title": "Cheat sheets",
    "cheatsheet.logs.title": "Log triage",
    "cheatsheet.logs.hint": "Find errors, follow logs, count hits",
    "cheatsheet.rename.title": "Batch rename",
    "cheatsheet.rename.hint": "Rename by pattern, bulk replace",
    "cheatsheet.archives.title": "Archives",
    "cheatsheet.archives.hint": "tar, gzip and zip recipes",
    "cheatsheet.stats.title": "Text stats",
    "cheatsheet.stats.hint": "Line counts, word frequency, aggregation",
    "settings.title": "Settings",
    "settings.language": "Language",
    "settings.theme": "Theme",
    "settings.theme.auto": "System",
    "settings.theme.light": "Light",
    "settings.theme.dark": "Dark",
    "settings.token": "API token",
    "settings.tokenHint": "Session token printed by knowgraph serve",
    "settings.save": "Save",
    "settings.saved": "Saved",
    "settings.pack": "Knowledge pack",
    "settings.engine": "Graph engine",
    "about.title": "About",
    "about.body": "knowGraph is a search-first knowledge app for Linux commands: offline packs, snapshot storage, and an embedded command graph.",
    "about.data": "Data sources",
    "about.license": "Licenses",
  },
};

interface I18nValue {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (key: string) => string;
}

const I18nContext = createContext<I18nValue | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => {
    const stored = localStorage.getItem("knowgraph.lang");
    return stored === "en" ? "en" : "zh";
  });

  useEffect(() => {
    document.documentElement.lang = lang === "zh" ? "zh-CN" : "en";
  }, [lang]);

  const value = useMemo<I18nValue>(
    () => ({
      lang,
      setLang: (next: Lang) => {
        localStorage.setItem("knowgraph.lang", next);
        setLangState(next);
      },
      t: (key: string) => messages[lang][key] ?? key,
    }),
    [lang],
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nValue {
  const value = useContext(I18nContext);
  if (!value) {
    throw new Error("useI18n must be used inside I18nProvider");
  }
  return value;
}

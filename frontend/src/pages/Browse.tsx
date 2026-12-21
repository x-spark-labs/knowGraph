import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import { useI18n } from "../i18n";

interface Cluster {
  key: string;
  members: string[];
}

export default function Browse() {
  const { category } = useParams();
  const { t } = useI18n();
  const [clusters, setClusters] = useState<Cluster[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .clusters("category")
      .then((data) => setClusters(data.clusters))
      .catch((err) => setError(String(err)))
      .finally(() => setLoading(false));
  }, []);

  if (error) {
    return <div className="error-banner">{error}</div>;
  }

  if (loading && clusters.length === 0) {
    return <div className="skeleton" />;
  }

  if (category) {
    const cluster = clusters.find((item) => item.key === category);
    return (
      <div>
        <h1>{category}</h1>
        <p className="muted">
          {cluster ? `${cluster.members.length} ${t("browse.count")}` : t("common.loading")}
        </p>
        <div className="card-grid">
          {(cluster?.members ?? []).map((name) => (
            <Link key={name} className="card" to={`/c/${encodeURIComponent(name)}`}>
              <h3>{name}</h3>
            </Link>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div>
      <h1>{t("browse.title")}</h1>
      <div className="card-grid">
        {clusters.map((cluster) => (
          <Link key={cluster.key} className="card" to={`/browse/${encodeURIComponent(cluster.key)}`}>
            <h3>{cluster.key}</h3>
            <p>
              {cluster.members.length} {t("browse.count")}
            </p>
          </Link>
        ))}
      </div>
    </div>
  );
}

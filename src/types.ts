export interface FileNode {
  name: string;
  path: string;
  type: 'file' | 'folder';
  description?: string;
  language?: string;
  content?: string;
  children?: FileNode[];
  badge?: string;
}

export interface DockerService {
  name: string;
  containerName: string;
  image: string;
  ports: string[];
  purpose: string;
  volumes?: string[];
  status: 'configured' | 'pending';
}

export interface EnvVariable {
  key: string;
  defaultValue: string;
  description: string;
  category: 'App' | 'PostgreSQL' | 'Qdrant' | 'Redis' | 'LLM' | 'ATS';
}

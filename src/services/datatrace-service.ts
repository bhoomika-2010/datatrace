import { datasets, models, projects, runs } from "@/data/mock-data";
import type { Dataset, Model, Project, Run } from "@/types/datatrace";

const delay = (ms = 250) => new Promise((resolve) => setTimeout(resolve, ms));
export interface DataTraceService {
  getProjects(): Promise<Project[]>; getDatasets(): Promise<Dataset[]>; getRuns(): Promise<Run[]>; getModels(): Promise<Model[]>;
}
export const mockDataTraceService: DataTraceService = {
  async getProjects() { await delay(); return projects; }, async getDatasets() { await delay(); return datasets; },
  async getRuns() { await delay(); return runs; }, async getModels() { await delay(); return models; },
};
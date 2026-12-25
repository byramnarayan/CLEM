import { useQuery } from "@tanstack/react-query";
import { proofApi } from "./requests";

export const useProof = () => useQuery({ queryKey: ["proof"], queryFn: proofApi.view });

export const useCovariates = () => useQuery({ queryKey: ["covariates"], queryFn: proofApi.covariates });

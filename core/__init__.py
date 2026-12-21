"""SONDA validation package.

Modules, in the order the pipeline uses them:
    sonda_utils      pipeline: loads and prepares the data, runs the validators
    sonda_validator  validation rules, one method per variable
    dqc              flags, cascade and the query that writes the DQC codes
    csv_output       writes the monthly CSVs
"""

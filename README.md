Some code is maintained on the server, I will update as soon as possible
# RiskSpotter: Bridging Patch Commits and Risk Propagation Through Risky Function Detection

## 💡 Abstract
In this paper, we first introduce the concept of risky functions, explicitly addressing the limitations of previous vulnerability detection works in risky function entanglement and propagation, and then propose our framework, RiskSpotter, designed to automatically classify risky functions from vulnerability patches. To prove its effectiveness, we conduct a benchmark-based evaluation using over 6,000 manually labeled risky functions in patching commits, showing that our method surpasses the state-of-the-art by approximately 40\% in accuracy. Furthermore, a user study confirms that our approach enables users to make more informed decisions when identifying risky functions. These results suggest that RiskSpotter can serve as a predominant tool for tracing risky functions. Our work not only rectifies the shortcomings of existing works but also provides a concrete step toward a more reliable vulnerability assessment.

## 🏠 Framework
![Framework](./image/framework.png)

## 📇 Contents
|           Folder/File           |    Description     |
| :--------------------------:    | :----------------: |
|   [Collect_Data](Collect_Data)  |This file is used to download the repository, nvd, and commit information based on the cve id and commit link information.|
|[FCSM/handlers](FCSM/handlers)   |This is used to extract the original candidate list based on changes to the previous and previous repo.               |
|[FCGPM/handlers](FCGPM/handlers) |This is used to process the global call graph for each repo.                       |
|[FCGPM/target](FCGPM/target)     |This is used to extract the connected subgraph from the global graph that contains the candidate node list.           |
|[FCGPM/prune](FCGPM/prune)       |This is used for pruning candidate node list connected graphs.                       |
|[RFCM](RFCM)                     |This is used to batch generate corresponding prompt and large model interactions.                       |
|[Raw_Data](Raw_Data)             |This is the raw data that we manually annotated.                    |
|[Prompt](Prompt)                 |Some prompt templates we use can be found here.                    |

## 📕 Data Description
|           Features           |    Column Name in the CSV     |                         Description                          |
| :--------------------------: | :---------------------------: | :----------------------------------------------------------: |
|      CVE ID                  |      Id                       | Common Vulnerabilities and Exposures Identifier              |
|   Commit Links               |   Link                        |  URLs to a specific patch commit                             |
|     CVE Description          |     Description               | Full CVE description recorded in the NVD database            |
|          Commit Message      |          Message              |   Description of modifications left by maintainers           |
|        Commit Codes          |        Codes                  |                Code modifications introduced by the commit   |
|    Risky Functions           |    Risky                      | Functions identified as \\ risky functions in the patch      |

## ⚙️ Processes
### Step 1
You need to prepare the initial data based on the CVE ID you want to crawl and the corresponding commit link. Then, follow the instructions in the [Collect_Data](Collect_Data) folder to crawl the required information and repository code. Please pay attention to your storage path, as the warehouse will be large; we spent almost 2 TB to store the data warehouse for our experiment.

### Step 2
After collecting the repositories with the patch modifications, you can use the code in the FCSM module to extract the candidate list. Please ensure that the paths correspond to those from the first step, and provide the repository numbers that need to be processed.

### Step 3
After completing the data collection in the first step, you can modify the previous warehouse input to FCGPM based on the patches to obtain the global connected graph. Then, you can derive the current minimum connected graph using the candidate list. Note that this step can also be performed at the end, as the candidate list may be optimized later.

### Step 4
After organizing and collecting the useful information, you can filter the candidate list using the final RFCM, and employ the CoT (Chain of Thought) methodology to produce the final output of Risky Functions.

## 🔎 Appendix
Since the paper can not be written in the paper, the specific data of the user's usefulness to the tools we provide are shown below.
![Useful](./image/useful.png)

## 🗒️ Template
Define the mode of the Prompt. More details can be found in the Prompt folder.
```json ```
{
    "role": "xxxxxx",
    "task": "xxxxxx",
    "information": {
        "CVE": {xxxxxx},
        "Commit": {xxxxxx},
        "References": {xxxxxx}
    },
    "rules": {
        "1": "xxxxxx",
        "2": "xxxxxx",
        ...          ,
        "n": "xxxxxx"
    }
}


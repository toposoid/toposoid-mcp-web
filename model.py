from pydantic import BaseModel, RootModel, Field
from typing import List, Dict, Literal, Union
from enum import Enum
import json
from fastapi import Form
from ToposoidCommon.model import SearchResultEdges, AnalyzedEdge, KnowledgeSentenceSet


class UploadStatusMCP(BaseModel):
    status: str
    statusCode: int
    message: str

class DocumentUploadResponseMCP(BaseModel):
    documentId: str    
    uploadStatusMCP:UploadStatusMCP

class DocumentRegisterProgressResponseMCP(BaseModel):
    latestState: str
    totalCount: int
    registeredCount: int

class SearchStatusMCP(BaseModel):
    status: str = Field(description="Search processing status.")
    message: str = Field(description="An error message if the status is 'failure'; an empty string if the status is 'success'.")

class SearchResponseMCP(BaseModel):
    searchResultEdges:SearchResultEdges
    searchStatusMCP:SearchStatusMCP


#--------------------------------------------------------------------


#下記クラスは、バリデーションをしっかりと記載する。

class DeductionStatusMCP(BaseModel):
    status: str = Field(description="Inference preparation or inference processing status(`success` or `failure`).")
    message: str = Field(description="An error message if the status is 'failure'; an empty string if the status is 'success'.")

class SentenceInfoRequestMCP(BaseModel):
    sentence: str = Field(description= "Sentence text to be analyzed. Only Japanese and English are supported. Always provide the sentence text in affirmative form. To represent a negative proposition, set `isNegativeSentence` to `True`.")
    isNegativeSentence: bool = Field(description="Whether the sentence represents a negative proposition.")

class SentenceRelationsRequestMCP(BaseModel):    
    operator: str = Field(description="Logical operator connecting the source and destination sentences. The logical operators that can be specified are `AND` or `OR`.")
    sourceIndex: int = Field(description="An index used to identify the source sentence within a corresponding list of sentences. The list of sentences refers to either `premiseSentences` or `claimSentences` from `SentenceForDeductionRequestMCP`. It is not possible to specify an index that spans across both `premiseSentences` and `claimSentences`.")
    destinationIndex: int = Field(description="An index used to identify the destination sentence within a corresponding list of sentences. The list of sentences refers to either `premiseSentences` or `claimSentences` from `SentenceForDeductionRequestMCP`. It is not possible to specify an index that spans across both `premiseSentences` and `claimSentences`.")

class SentenceForDeductionRequestMCP(BaseModel):
    deductionType: int = Field(description="`deductionType`, specify `1` for propositions that must be true for the purpose of the inference, and `2`.") 
    premiseSentences: List[SentenceInfoRequestMCP] = Field(description="Sentences used as premises for the deduction.")
    premiseRelations: List[SentenceRelationsRequestMCP] = Field(description="Logical relations between the premise sentences.")
    claimSentences: List[SentenceInfoRequestMCP]= Field(description="Sentences representing the claim to be proved.")
    claimRelations: List[SentenceRelationsRequestMCP] = Field(description="Logical relations between the claim sentences.")

class FeatureInfoRequestMCP(BaseModel):
    sentenceId: str = Field(description="Unique identifier of the sentence.")
    isWholeSentence: bool = Field(description="Whether the feature applies to the entire sentence. If isWholeSentence is True, set surfaceIndex to -1.")
    surfaceIndex: int = Field(description="The feature is applied to an index within the `surfaces` list of `SentenceInfoResponseMCP`. The `surfaces` list consists of words or phrases obtained by segmenting a sentence through predicate-argument structure analysis. If `isWholeSentence` is `False`, the feature specifies an index within this `surfaces` list.")
    featureType: int = Field(description="Set 1 for images and 2 for tabular data.")
    filepath: str = Field(description="Specify the filename of an image or a tabular data file. Tabular data must be in one of the following formats: CSV, TSV, XLSX, or XLS. You may also provide a relative path starting from either the `inbox_images` or `inbox_tables` directory, both of which are located directly within the working folder (`toposoid/ai_workspace`). Once processing is successfully completed, the file will be automatically moved to the `used` directory.")    
    sheetname: str = Field(description="For an Excel sheet, specify the sheet name. Otherwise, set an empty string.")

class FeatureInfoResponseMCP(BaseModel):
    sentenceId: str = Field(description="Unique identifier of the sentence.")
    isWholeSentence: bool = Field(description="Whether the feature applies to the entire sentence. If `isWholeSentence` is `True`, `surfaceIndex` is set to -1.")
    surfaceIndex: int = Field(description="The feature is applied to an index within the `surfaces` list of `SentenceInfoResponseMCP`. The `surfaces` list consists of words or phrases obtained by segmenting a sentence through predicate-argument structure analysis. If `isWholeSentence` is `False`, the feature specifies an index within this `surfaces` list.")
    featureType: int = Field(description="1 is set for images, and 2 is set for tabular data.")
    url: str = Field(description="A temporarily stored URL for a feature. In Toposoid, all uploaded files are scanned, and the URL is finalized once they pass the check.")
    sheetname: str = Field(description="For an Excel sheet, specify the sheet name. Otherwise, set an empty string.")

class SentenceInfoResponseMCP(BaseModel):
    sentenceId: str = Field(description="Unique identifier of the sentence.")
    sentence: str = Field(description="Sentence text to be analyzed.")
    isNegativeSentence: bool = Field(description="Whether the sentence represents a negative proposition.")
    surfaces: List[Dict] = Field(description="A list of segments obtained by performing predicate-argument structure analysis on a text.")
    features: List[FeatureInfoResponseMCP] = Field(description="Features (such as image or tabular data) associated with the entire text or with individual elements of a list derived from the text via predicate-argument structure analysis.")

class SentenceForDeductionResponseMCP(BaseModel):
    deductionType: int = Field(description="`deductionType`, specify `1` for propositions that must be true for the purpose of the inference, and `2`.") 
    premiseSentences: List[SentenceInfoResponseMCP] = Field(description="Sentences used as premises for the deduction.")
    premiseRelations: List[SentenceRelationsRequestMCP] = Field(description="Logical relations between the premise sentences.")
    claimSentences: List[SentenceInfoResponseMCP]= Field(description="Sentences representing the claim to be proved.")
    claimRelations: List[SentenceRelationsRequestMCP] = Field(description="Logical relations between the claim sentences.")
    deductionStatus: DeductionStatusMCP = Field(description="Inference preparation status")

#SentenceForDeductionResponseMCPを何度かやりとりして、画像、テーブル情報を追加していく。
class FeatureForDeductionRequestMCP(BaseModel):
    sentenceForDeductionResponseMCP:SentenceForDeductionResponseMCP = Field(description="Structured deduction data returned by `prepare_proposition_for_deduction` or a previous call to `add_feature_for_deduction`. When adding multiple features, pass the response from the immediately preceding call.")
    featureInfoRequestMCP:FeatureInfoRequestMCP = Field(description="The image or tabular-data feature to associate with a sentence or one of its surfaces. Only one feature can be added per request.")
    #Listにすべきか、単品とするか？　人が操作するのであれば、一個、一個やった方が良いのでListにしない方が良い。AIが判断して画像やテーブルをつけるのであればListでも良いかも。→ どちらにしてもFileのチェックがあるので一つづつにする。


class PrepairingKnowledgeLeafMCP(BaseModel):
    type: Literal["leaf"] = "leaf"
    leaf: SentenceForDeductionResponseMCP

class PrepairingKnowledgeNodeMCP(BaseModel):
    type: Literal["node"] = "node"
    operator: str = Field(..., description="論理演算子 (AND, ORのみ)")
    knowledgeLeft: 'PrepairingKnowledgeTreeMCP'
    knowledgeRight: 'PrepairingKnowledgeTreeMCP'

PrepairingKnowledgeTreeMCP = Union[PrepairingKnowledgeNodeMCP, PrepairingKnowledgeLeafMCP]
PrepairingKnowledgeNodeMCP.model_rebuild()


class MatchedFeatureInfoMCP(BaseModel):
    featureId:str = Field(description="An ID that uniquely identifies items—such as images or tabular data—stored as vector data.")
    featureType:int = Field(description="The type of data stored in a vector database, identified by the following integer. 1:SENTENCE, 2:IMAGE, 3:TABLE")
    similarity:float = Field(description="Similarity to images or tabular data contained within a given proposition")

class KnowledgeBaseSideInfoMCP(BaseModel):
    propositionId:str = Field(description="An ID that uniquely identifies knowledge consistent with a given proposition.")
    sentenceId:str = Field(description="An ID that uniquely identifies a statement within the knowledge base that corresponds to a statement contained in a given proposition.")
    featureInfoList:List[MatchedFeatureInfoMCP] = Field(description="List of MatchedFeatureInfoMCP.")
    deductionUnits:List[str] = Field(description="A set of units determined to be consistent when a given proposition is checked against the knowledge base.")
    isNegativeMeaning:bool = Field(False, description="Returns True if a statement contained within the given proposition is determined to be negated by a statement found in the knowledge identified by the corresponding `sentenceId`; otherwise, returns False.") 

class AnalyzedNodeMCP(BaseModel):
    sentence: str = Field(description="A single sentence contained within a given proposition.")
    assignment: int = Field(description="The result of the inference. The meaning of an integer is as follows: 0:Cannot determine the truth or false., 1:A Case determined to be true based on a knowledge base., 2:A Case determined to be false based on a knowledge base., 3:A case in which a knowledge base was found to contain self-contradictions., 4:A case where truth or falsity is irrelevant to reasoning., 5:A case where a combination resulting in 'True' is selected as the outcome of MAXSAT., 6:A case where a combination resulting in 'False' is selected as the outcome of MAXSAT") 
    reasons: List[KnowledgeBaseSideInfoMCP] = Field(description="List of KnowledgeBaseSideInfoMCP.")
    status: str  = Field(description="Status of inference results. The status is one of the following: `OPTIMUM FOUND`:A case in which an optimal solution capable of making the given proposition true was obtained., `TRIVIAL`:Cases where the truth or falsehood could be determined from the knowledge base.,  `UNREASONABLE`:A case where no combination could be found that makes the given proposition true.")
    isNegativeSentence: bool = Field(description="isNegativeSentence configured in SentenceInfoResponseMCP")

class AnalyzedEdgeMCP(BaseModel):
    source:AnalyzedNodeMCP = Field(description="AnalyzedNodeMCP As a propositional block")
    target:AnalyzedNodeMCP = Field(description="AnalyzedNodeMCP As a propositional block")
    value:str = Field(description="The logical relationship between source and target; one of AND, OR, or IMP.")   

class DeductionResultMCP(BaseModel):
    analyzedEdges: List[AnalyzedEdgeMCP] = Field(description=("Edges analyzed during the deduction process, representing the relationships and inference results between propositions."))
    deductionStatus: DeductionStatusMCP = Field(description=("Deduction processing status. If the status is `failure`, `message` contains the error details."))

class EvidenceMCP(BaseModel):
    documentId:str = Field(description="An ID that identifies a document stored in a knowledge base.")
    filename:str = Field(description="Document name stored in the knowledge base.")
    sentences:List[str] = Field(description="A set of statements in a knowledge base that are consistent with a given proposition.")
    images:List[str]= Field([], description="A list of URLs for image data within a knowledge base that are consistent with a given proposition.")
    tables:List[str]= Field([], description="A list of URLs for tabular data within a knowledge base that are consistent with a given proposition.")




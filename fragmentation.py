# -- MS1
# -- SELECT * FROM User
# -- WHERE region = 'Beijing';

# -- SELECT * FROM Article 
# -- WHERE category = 'science'


# -- MS2 
# -- SELECT * FROM User
# -- WHERE region = 'HongKong';

# -- SELECT * FROM Article 
# -- WHERE category = 'science' OR category = 'technology'

def get_user_frag(user):
    region = user["region"]

    if region == "Beijing":
        return "dbms1"

    elif region == "Hong Kong":
        return "dbms2"

def get_article_frag(article):
    if article["category"] == "science":
        return ["dbms1", "dbms2"]

    elif article["category"] == "technology":
        return ["dbms2"]
    
def get_read_frag(read, uid_region):
    region = uid_region[read["uid"]]

    if region == "Beijing":
        return "dbms1"

    elif region == "Hong Kong":
        return "dbms2"

def get_be_read_frag(be_read, aid_category):
    category = aid_category[be_read["aid"]]

    if category == "science":
        return ["dbms1", "dbms2"]

    elif category == "technology":
        return ["dbms2"]

def get_popular_rank_frag(rank):
    granularity = rank["temporalGranularity"]

    if granularity == "daily":
        return "dbms1"

    elif granularity in ["weekly", "monthly"]:
        return "dbms2"
